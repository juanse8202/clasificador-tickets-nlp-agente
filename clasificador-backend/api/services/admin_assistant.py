"""Herramientas administrativas y propuestas transaccionales con confirmación humana."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from api.db import OPEN_STATES, log_event
from api.services.routing import RoutingError, update_ticket

OPEN = ','.join('?' for _ in OPEN_STATES)
PROPOSAL_TTL = 15 * 60


class EmptyArgs(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class AreaArgs(EmptyArgs):
    area_id: int = Field(gt=0)


class TicketsArgs(EmptyArgs):
    area_id: int | None = Field(default=None, gt=0)
    unassigned: bool = False
    status: Literal['abiertos', 'nuevo', 'revision_manual', 'asignado', 'en_progreso', 'resuelto', 'cerrado'] = 'abiertos'
    limit: int = Field(default=20, ge=1, le=50)


class ProposalArgs(AreaArgs):
    limit: int = Field(default=20, ge=1, le=20)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def assignment_snapshot(conn, area_id, limit):
    area = conn.execute('SELECT id,nombre,activa FROM areas WHERE id=?', (area_id,)).fetchone()
    if not area or not area['activa']:
        raise ValueError('El área no existe o está inactiva.')
    tickets = [dict(r) for r in conn.execute(
        "SELECT id,codigo,actualizado_en FROM tickets WHERE area_id=? AND estado='nuevo' "
        'AND empleado_id IS NULL AND requiere_revision=0 ORDER BY creado_en,id LIMIT ?', (area_id, limit))]
    employees = [dict(r) for r in conn.execute(
        f'SELECT e.id,e.nombre,(SELECT COUNT(*) FROM tickets t WHERE t.empleado_id=e.id '
        f'AND t.estado IN ({OPEN})) AS abiertos FROM empleados e '
        'WHERE e.area_id=? AND e.activo=1 ORDER BY e.id', (*OPEN_STATES, area_id))]
    return {'area': dict(area), 'tickets': tickets, 'employees': employees, 'limit': limit}


def create_proposal(conn, area_id, limit):
    snapshot = assignment_snapshot(conn, area_id, limit)
    if not snapshot['tickets']:
        return {'error': 'No hay tickets nuevos sin asignar y sin revisión pendiente en esta área.'}
    if not snapshot['employees']:
        return {'error': 'No hay empleados activos en esta área.'}
    loads = {e['id']: e['abiertos'] for e in snapshot['employees']}
    assignments = []
    for ticket in snapshot['tickets']:
        employee = min(snapshot['employees'], key=lambda e: (loads[e['id']], e['id']))
        assignments.append({'ticket_id': ticket['id'], 'codigo': ticket['codigo'],
                            'empleado_id': employee['id'], 'empleado': employee['nombre'],
                            'carga_antes': loads[employee['id']], 'carga_despues': loads[employee['id']] + 1})
        loads[employee['id']] += 1
    plan = {'id': str(uuid4()), 'area_id': area_id, 'area': snapshot['area']['nombre'],
            'assignments': assignments, 'workload': snapshot['employees'],
            'projected_workload': [{'id': e['id'], 'nombre': e['nombre'], 'abiertos': loads[e['id']]}
                                   for e in snapshot['employees']],
            'limit': limit, 'expires_at': int(time.time()) + PROPOSAL_TTL,
            'criterion': 'Menor cantidad de tickets abiertos; desempate por ID. Tickets más antiguos primero.'}
    conn.execute('INSERT INTO admin_agent_proposals (id,status,expires_at,plan_json,snapshot_sha256) '
                 "VALUES (?,'pending',?,?,?)",
                 (plan['id'], plan['expires_at'], json.dumps(plan, ensure_ascii=False), fingerprint(snapshot)))
    conn.commit()
    return {'proposal': plan}


def resolve_proposal(conn, proposal_id, resolution):
    """Todo el lote o nada; reintentar una confirmación no repite eventos."""
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM admin_agent_proposals WHERE id=?', (proposal_id,)).fetchone()
        if row is None:
            raise HTTPException(404, 'La propuesta no existe.')
        plan = json.loads(row['plan_json'])
        if row['status'] == 'applied' and resolution == 'confirm':
            conn.rollback()
            return {'status': 'applied', 'proposal': plan, 'already_applied': True}
        if row['status'] == 'cancelled' and resolution == 'cancel':
            conn.rollback()
            return {'status': 'cancelled', 'proposal': plan}
        if row['status'] != 'pending':
            raise HTTPException(409, 'La propuesta ya fue resuelta.')
        if resolution == 'cancel':
            conn.execute("UPDATE admin_agent_proposals SET status='cancelled' WHERE id=?", (proposal_id,))
            conn.commit()
            return {'status': 'cancelled', 'proposal': plan}
        if row['expires_at'] <= time.time():
            raise HTTPException(409, 'La propuesta expiró. Solicita un reparto actualizado.')
        try:
            current = assignment_snapshot(conn, plan['area_id'], plan['limit'])
        except ValueError as exc:
            conn.execute('UPDATE admin_agent_proposals SET expires_at=0 WHERE id=?', (proposal_id,))
            conn.commit()
            raise HTTPException(409, str(exc)) from exc
        if fingerprint(current) != row['snapshot_sha256']:
            conn.execute('UPDATE admin_agent_proposals SET expires_at=0 WHERE id=?', (proposal_id,))
            conn.commit()
            raise HTTPException(409, 'Los tickets o la carga del equipo cambiaron. Solicita otra propuesta.')
        for item in plan['assignments']:
            update_ticket(conn, item['ticket_id'], {'empleado_id': item['empleado_id']}, commit=False)
            log_event(conn, item['ticket_id'], 'asignacion_asistente',
                      {'proposal_id': proposal_id, 'empleado_id': item['empleado_id'],
                       'confirmado_por': 'admin'}, 'admin')
        conn.execute("UPDATE admin_agent_proposals SET status='applied' WHERE id=?", (proposal_id,))
        conn.commit()
        return {'status': 'applied', 'proposal': plan, 'already_applied': False}
    except RoutingError as exc:
        conn.rollback()
        raise HTTPException(exc.status, exc.detail) from exc
    except Exception:
        conn.rollback()
        raise


class AdminTools:
    def __init__(self, conn):
        self.conn = conn
        self.known_areas = set()
        self.ticket_areas = set()
        self.workload_areas = set()

    def run(self, name, arguments):
        schemas = {'list_areas': EmptyArgs, 'list_tickets': TicketsArgs,
                   'employee_workload': AreaArgs, 'propose_assignments': ProposalArgs}
        if name not in schemas:
            return {'error': 'Herramienta no permitida.'}
        try:
            args = schemas[name].model_validate(arguments)
        except ValidationError:
            return {'error': 'Argumentos no válidos para la herramienta.'}
        if name == 'list_areas':
            rows = [dict(r) for r in self.conn.execute('SELECT id,nombre,activa FROM areas ORDER BY nombre')]
            self.known_areas = {r['id'] for r in rows}
            return {'areas': rows}
        if args.area_id is not None and args.area_id not in self.known_areas:
            return {'error': 'Primero consulta list_areas y usa un ID observado.'}
        if name == 'list_tickets':
            clauses, params = [], []
            if args.status == 'abiertos':
                clauses.append(f't.estado IN ({OPEN})'); params.extend(OPEN_STATES)
            else:
                clauses.append('t.estado=?'); params.append(args.status)
            if args.area_id is not None:
                clauses.append('t.area_id=?'); params.append(args.area_id)
            if args.unassigned:
                clauses.append('t.empleado_id IS NULL')
            where = ' WHERE ' + ' AND '.join(clauses)
            total = self.conn.execute('SELECT COUNT(*) FROM tickets t' + where, params).fetchone()[0]
            rows = [dict(r) for r in self.conn.execute(
                'SELECT t.id,t.codigo,t.estado,t.requiere_revision,t.creado_en,a.nombre AS area,'
                'e.nombre AS empleado FROM tickets t LEFT JOIN areas a ON a.id=t.area_id '
                'LEFT JOIN empleados e ON e.id=t.empleado_id' + where +
                ' ORDER BY t.creado_en,t.id LIMIT ?', (*params, args.limit))]
            self.ticket_areas.add(args.area_id)
            return {'tickets': rows, 'total': total, 'shown': len(rows), 'truncated': total > len(rows)}
        if name == 'employee_workload':
            employees = [dict(r) for r in self.conn.execute(
                f'SELECT e.id,e.nombre,e.activo,a.activa AS area_activa, '
                f'(SELECT COUNT(*) FROM tickets t WHERE t.empleado_id=e.id AND t.estado IN ({OPEN})) '
                'AS abiertos FROM empleados e JOIN areas a ON a.id=e.area_id WHERE e.area_id=? ORDER BY e.id',
                (*OPEN_STATES, args.area_id))]
            self.workload_areas.add(args.area_id)
            return {'employees': employees}
        if args.area_id not in self.ticket_areas or args.area_id not in self.workload_areas:
            return {'error': 'Consulta tickets y carga de empleados del área antes de proponer.'}
        try:
            return create_proposal(self.conn, args.area_id, args.limit)
        except ValueError as exc:
            return {'error': str(exc)}
