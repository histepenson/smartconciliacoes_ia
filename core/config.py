# core/config.py
from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Configuracoes da aplicacao."""

    # Aplicacao
    APP_NAME: str = "SmartConciliacoes IA"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"

    # Autenticacao servico-a-servico (conciliacao-api chama esta API com esse header)
    API_KEY: str = ""

    # IA -- opcional. Sem chave, o diagnostico continua funcionando,
    # so' nao gera a explicacao em linguagem 9 (fica so' o estruturado).
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Agente com ferramentas (Claude) -- hoje usado na conciliacao de impostos.
    # Sem ANTHROPIC_API_KEY, o dominio cai no diagnostico deterministico puro.
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-5-5"
    IA_AGENTE_EFFORT: str = "medium"
    IA_AGENTE_MAX_PASSOS: int = 8

    # RAG -- banco Postgres dedicado (pgvector), segmentado do banco principal
    # do conciliacao-api. Sem isso, a busca de conhecimento fica desabilitada
    # e o diagnostico segue sem contexto adicional (so' o fallback determinístico).
    DATABASE_URL: str = ""
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIMENSIONS: int = 1536

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Retorna instancia cacheada das configuracoes."""
    return Settings()


settings = get_settings()
