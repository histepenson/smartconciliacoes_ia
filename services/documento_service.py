"""
CRUD de Documento/Chunk -- chamado tanto pelo servidor MCP (mcp_server/)
quanto pelo endpoint REST (routers/conhecimento_router.py), para nao
duplicar a logica de chunking/embedding em dois lugares.
"""
import hashlib
import logging

from sqlalchemy.orm import Session

from core.embeddings import gerar_embeddings_lote
from models import Chunk, Documento
from services.chunking_service import dividir_em_chunks

logger = logging.getLogger(__name__)


def _hash_conteudo(conteudo: str) -> str:
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()


def _criar_chunks(db: Session, documento: Documento) -> int:
    pedacos = dividir_em_chunks(documento.conteudo_original)
    if not pedacos:
        return 0
    embeddings = gerar_embeddings_lote(pedacos)
    for ordem, (pedaco, embedding) in enumerate(zip(pedacos, embeddings)):
        db.add(
            Chunk(
                documento_id=documento.id,
                dominio=documento.dominio,
                empresa_id=documento.empresa_id,
                conteudo=pedaco,
                embedding=embedding,
                ordem=ordem,
            )
        )
    return len(pedacos)


def criar_documento(
    db: Session,
    titulo: str,
    dominio: str,
    conteudo: str,
    empresa_id: int | None = None,
    origem: str = "manual",
) -> Documento:
    """Cria o documento e seus chunks. Se ja existir um documento identico
    (mesmo conteudo/dominio/empresa) so' retorna o existente -- evita
    reembedar e duplicar entradas ao rodar o seed novamente."""
    hash_conteudo = _hash_conteudo(conteudo)
    existente = (
        db.query(Documento)
        .filter(
            Documento.hash == hash_conteudo,
            Documento.dominio == dominio,
            Documento.empresa_id == empresa_id,
        )
        .first()
    )
    if existente:
        logger.info("Documento identico ja existe (id=%s) -- ingestao ignorada", existente.id)
        return existente

    documento = Documento(
        titulo=titulo,
        dominio=dominio,
        empresa_id=empresa_id,
        conteudo_original=conteudo,
        origem=origem,
        hash=_hash_conteudo(conteudo),
    )
    db.add(documento)
    db.flush()

    qtd_chunks = _criar_chunks(db, documento)
    db.commit()
    db.refresh(documento)
    logger.info(
        "Documento criado: id=%s titulo=%s dominio=%s empresa_id=%s chunks=%s",
        documento.id, documento.titulo, documento.dominio, documento.empresa_id, qtd_chunks,
    )
    return documento


def listar_documentos(
    db: Session, dominio: str | None = None, empresa_id: int | None = None
) -> list[Documento]:
    query = db.query(Documento)
    if dominio:
        query = query.filter(Documento.dominio == dominio)
    if empresa_id is not None:
        query = query.filter(Documento.empresa_id == empresa_id)
    return query.order_by(Documento.created_at.desc()).all()


def remover_documento(db: Session, documento_id: int) -> bool:
    documento = db.get(Documento, documento_id)
    if not documento:
        return False
    db.delete(documento)
    db.commit()
    return True


def reindexar_documento(db: Session, documento_id: int) -> Documento | None:
    documento = db.get(Documento, documento_id)
    if not documento:
        return None
    db.query(Chunk).filter(Chunk.documento_id == documento.id).delete()
    _criar_chunks(db, documento)
    db.commit()
    db.refresh(documento)
    return documento
