from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func
from pgvector.sqlalchemy import Vector

from core.config import settings
from db import Base


class Chunk(Base):
    """
    Pedaco de um Documento ja embedado, pronto para busca por similaridade.
    dominio/empresa_id sao denormalizados a partir do Documento pai para
    filtrar sem join na hora do retrieval.
    """

    __tablename__ = "chunk"

    id = Column(Integer, primary_key=True, autoincrement=True)
    documento_id = Column(Integer, ForeignKey("documento.id", ondelete="CASCADE"), nullable=False, index=True)
    dominio = Column(String(30), nullable=False, index=True)
    empresa_id = Column(Integer, nullable=True, index=True)
    conteudo = Column(Text, nullable=False)
    embedding = Column(Vector(settings.EMBEDDING_DIMENSIONS), nullable=False)
    ordem = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
