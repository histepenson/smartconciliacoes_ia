from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import traceback

from routers.fiscal_router import router as fiscal_router
from routers.financeiro_router import router as financeiro_router
from routers.bancario_router import router as bancario_router
from routers.estoque_router import router as estoque_router
from routers.analise_router import router as analise_router
from routers.conhecimento_router import router as conhecimento_router
from middleware.auth import ExigirApiKeyASGI
from mcp_server.server import mcp


@asynccontextmanager
async def lifespan(app: FastAPI):
    # O servidor MCP (streamable-http, montado em /mcp) precisa do seu
    # session_manager rodando durante toda a vida do processo -- Starlette
    # nao propaga automaticamente o lifespan de um sub-app montado via
    # app.mount(), entao entramos nesse contexto aqui explicitamente.
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="SmartConciliacoes IA",
    description="""
Engine de matching/diferencas (fiscal, financeiro, bancario, estoque) e
diagnostico de divergencias, consumido via API pelo conciliacao-api.
Expoe tambem o servidor MCP da base de conhecimento (RAG) em /mcp.
""",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={"detail": f"Erro interno do servidor: {str(exc)}"},
    )


@app.get("/", tags=["Health"])
def health():
    return {"status": "ok", "app": "smartconciliacoes_ia"}


app.include_router(fiscal_router, prefix="/api")
app.include_router(financeiro_router, prefix="/api")
app.include_router(bancario_router, prefix="/api")
app.include_router(estoque_router, prefix="/api")
app.include_router(analise_router, prefix="/api")
app.include_router(conhecimento_router, prefix="/api")

app.mount("/mcp", ExigirApiKeyASGI(mcp.streamable_http_app()))
