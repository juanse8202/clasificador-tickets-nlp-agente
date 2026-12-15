import React from 'react'

export default function Pagination({ page, pageSize, total, onPage, disabled = false, noun = 'registros' }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const first = total ? (page - 1) * pageSize + 1 : 0
  const last = Math.min(page * pageSize, total)
  return <nav className="pager" aria-label={`Paginación de ${noun}`}>
    <span>{first}–{last} de {total} {noun}</span>
    <div>
      <button type="button" className="secondary-button small" disabled={disabled || page <= 1} onClick={() => onPage(page - 1)}>Anterior</button>
      <span>Página {page} de {pages}</span>
      <button type="button" className="secondary-button small" disabled={disabled || page >= pages} onClick={() => onPage(page + 1)}>Siguiente</button>
    </div>
  </nav>
}
