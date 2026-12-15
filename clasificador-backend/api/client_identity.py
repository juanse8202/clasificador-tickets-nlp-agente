"""Identidad anónima firmada para repartir el límite entre navegadores de una red."""
import hashlib
import hmac
import secrets

from fastapi import HTTPException, Request

from api.config import settings

COOKIE_NAME = 'ticket_browser'


def _sign(value: str) -> str:
    return hmac.new(settings.secret_key.encode(), ('browser:' + value).encode(), hashlib.sha256).hexdigest()


async def browser_identity(request: Request, call_next):
    cookie = request.cookies.get(COOKIE_NAME, '')
    value, _, signature = cookie.partition('.')
    valid = len(value) == 32 and hmac.compare_digest(signature, _sign(value))
    if not valid:
        value = secrets.token_hex(16)
    request.state.browser_id = value
    response = await call_next(request)
    if not valid:
        response.set_cookie(COOKIE_NAME, value + '.' + _sign(value), httponly=True,
                            samesite='lax', secure=request.url.scheme == 'https', max_age=86400)
    return response


def check_chat_limit(request: Request, limiter, per_browser: int) -> None:
    # No se confía en X-Forwarded-For enviado por el cliente. Uvicorn debe validar
    # los proxies autorizados antes de establecer request.client.
    ip = request.client.host if request.client else 'desconocido'
    if not limiter.allow('ip:' + ip, settings.chat_ip_limit_per_minute):
        raise HTTPException(429, 'Demasiados mensajes desde esta red. Inténtalo de nuevo en un minuto.')
    if not limiter.allow('browser:' + request.state.browser_id, per_browser):
        raise HTTPException(429, 'Alcanzaste el límite de mensajes. Inténtalo de nuevo en un minuto.')
