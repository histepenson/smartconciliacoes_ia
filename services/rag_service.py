"""
Retrieval em tempo real: dado um diagnostico ja calculado (determinístico),
busca no banco de conhecimento dedicado (Postgres + pgvector) os chunks mais
relevantes para o dominio da divergencia, considerando tanto conhecimento
global (empresa_id NULL -- regras de negocio) quanto conhecimento especifico
da empresa posicionada. Se o RAG nao estiver configurado (sem DATABASE_URL)
ou a busca falhar por qualquer motivo, degrada graciosamente para "sem
contexto adicional" -- igual ao restante do modulo de IA deste servico.
"""
import logging

from sqlalchemy import or_
from sqlalchemy.orm import Session

from core.embeddings import gerar_embedding
from models import Chunk, Documento

logger = logging.getLogger(__name__)

_TOP_K = 5


def buscar_contexto(
    db: Session | None,
    dominio: str,
    empresa_id: int | None,
    texto_consulta: str,
    top_k: int = _TOP_K,
) -> tuple[str, list[str]]:
    """Retorna (contexto_formatado, titulos_das_fontes). Ambos vazios se o
    RAG estiver desabilitado, sem resultado, ou em caso de erro."""
    if db is None or not texto_consulta.strip():
        return "", []

    try:
        embedding_consulta = gerar_embedding(texto_consulta)
    except Exception:
        logger.warning("Nao foi possivel gerar embedding da consulta RAG", exc_info=True)
        return "", []

    try:
        filtro_empresa = or_(Chunk.empresa_id == empresa_id, Chunk.empresa_id.is_(None))
        resultados = (
            db.query(Chunk, Documento.titulo)
            .join(Documento, Documento.id == Chunk.documento_id)
            .filter(Chunk.dominio == dominio)
            .filter(filtro_empresa)
            .order_by(Chunk.embedding.cosine_distance(embedding_consulta))
            .limit(top_k)
            .all()
        )
    except Exception:
        logger.warning("Falha ao consultar chunks no RAG", exc_info=True)
        return "", []

    if not resultados:
        return "", []

    blocos: list[str] = []
    fontes: list[str] = []
    for chunk, titulo in resultados:
        blocos.append(f"[{titulo}]\n{chunk.conteudo}")
        if titulo not in fontes:
            fontes.append(titulo)

    return "\n\n---\n\n".join(blocos), fontes


def montar_texto_consulta(dominio: str, motivos: list[dict]) -> str:
    """Sintetiza um texto de consulta a partir do diagnostico determinístico
    (causas + descricoes) para embedar e buscar no RAG -- nunca os registros
    brutos, so' o resumo, seguindo o mesmo principio anti-alucinacao do
    restante do ia_service."""
    partes = [f"dominio: {dominio}"]
    for motivo in motivos:
        causa = motivo.get("causa", "")
        descricao = motivo.get("descricao", "")
        partes.append(f"{causa}: {descricao}")
    return "\n".join(partes)
