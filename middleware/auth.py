from fastapi import Header, HTTPException
from starlette.responses import JSONResponse

from core.config import settings


def verificar_api_key(x_api_key: str = Header(default="")) -> None:
    """
    Autenticacao servico-a-servico: conciliacao-api (ou outro chamador) envia
    o header X-API-Key. Se API_KEY nao estiver configurada no ambiente, a
    verificacao e' desabilitada (conveniente em desenvolvimento local).
    """
    if not settings.API_KEY:
        return
    if x_api_key != settings.API_KEY:
        raise HTTPException(401, "X-API-Key invalida ou ausente")


class ExigirApiKeyASGI:
    """
    Mesma checagem de verificar_api_key, mas como middleware ASGI puro --
    necessario para proteger o servidor MCP montado via app.mount() (Starlette
    app crua, fora do sistema de Depends() do FastAPI).
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not settings.API_KEY:
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        api_key = headers.get(b"x-api-key", b"").decode()
        if api_key != settings.API_KEY:
            response = JSONResponse({"detail": "X-API-Key invalida ou ausente"}, status_code=401)
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
