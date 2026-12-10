"""
Conexao com o banco Postgres dedicado do RAG (documento/chunk + pgvector).
Segmentado do banco principal `concilia` do conciliacao-api -- este servico
tem seu proprio Postgres, proprio ciclo de vida, sem nenhuma FK cruzando
bancos (isolamento por empresa_id igual ao resto do sistema, so' que aqui
dentro de um banco a parte).

DATABASE_URL e' opcional: sem ela, o RAG fica desabilitado e o diagnostico
segue funcionando sem contexto adicional (mesmo espirito do OPENAI_API_KEY
opcional em core/config.py).
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from core.config import settings


def _normalizar_url(url: str) -> str:
    """Forca o driver psycopg2 (o instalado em requirements.txt).

    O Railway/Postgres pode entregar a URL como `postgres://` ou
    `postgresql+psycopg://` (psycopg 3, nao instalado) -- sem isso o
    servico nao sobe (ModuleNotFoundError: psycopg).
    """
    for prefixo in ("postgresql+psycopg://", "postgres://"):
        if url.startswith(prefixo):
            return "postgresql+psycopg2://" + url[len(prefixo):]
    return url


engine = create_engine(_normalizar_url(settings.DATABASE_URL), pool_pre_ping=True) if settings.DATABASE_URL else None
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine) if engine else None

Base = declarative_base()


def get_db():
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL nao configurada -- RAG desabilitado.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
