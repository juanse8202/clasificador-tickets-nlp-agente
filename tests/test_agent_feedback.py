import json
import sqlite3

from src.models.train_agent_feedback import reviewed_corrections, exclude_evaluation_overlaps


def feedback_database():
    connection = sqlite3.connect(':memory:')
    connection.executescript('''
        CREATE TABLE tickets(id INTEGER, mensaje TEXT, corregido INTEGER, area_id INTEGER, cliente_nombre TEXT);
        CREATE TABLE areas(id INTEGER, etiqueta_modelo TEXT);
        CREATE TABLE eventos_ticket(id INTEGER, ticket_id INTEGER, tipo TEXT, actor TEXT, detalle TEXT);
        INSERT INTO areas VALUES(1,'Finanzas');
        INSERT INTO tickets VALUES(1,'Cobro repetido de mi servicio',1,1,'Cliente del asistente');
        INSERT INTO tickets VALUES(2,'Predicción sin revisión',0,1,'Cliente del asistente');
        INSERT INTO tickets VALUES(3,'Marca de corrección sin auditoría',1,1,'Cliente del asistente');
    ''')
    return connection


def test_only_explicit_human_correction_becomes_training_feedback():
    conn = feedback_database()
    detail = json.dumps({'hacia': 'Finanzas', 'correccion_modelo': True})
    conn.execute('INSERT INTO eventos_ticket VALUES(1,1,?,?,?)', ('reasignacion_area', 'admin', detail))
    conn.execute('INSERT INTO eventos_ticket VALUES(2,3,?,?,?)', ('reasignacion_area', 'agente', detail))
    rows = reviewed_corrections(conn)
    assert len(rows) == 1
    assert rows[0]['department'] == 'Finanzas'
    assert rows[0]['source'] == 'propio_humano'
    assert rows[0]['text'] == 'Cobro repetido de mi servicio'
    conn.close()


def test_changed_area_does_not_reuse_old_review_label():
    conn = feedback_database()
    detail = json.dumps({'hacia': 'Ventas', 'correccion_modelo': True})
    conn.execute('INSERT INTO eventos_ticket VALUES(1,1,?,?,?)', ('reasignacion_area', 'admin', detail))
    assert reviewed_corrections(conn) == []
    conn.close()


def test_feedback_matching_evaluation_is_excluded():
    reserved = 'La cuota de mi servicio se cobró dos veces este mes'
    rows = [{'text': reserved, 'department': 'Finanzas'},
            {'text': 'El paquete está perdido y necesito localizarlo', 'department': 'Logística'}]
    accepted, skipped = exclude_evaluation_overlaps(rows, [reserved])
    assert accepted == [rows[1]]
    assert skipped == 1
