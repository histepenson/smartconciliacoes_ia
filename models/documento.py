from sqlalchemy import Column, DateTime, Integer, String, Text, func

from db import Base


class Documento(Base):
    """
    Um documento de conhecimento (regra de negocio, glossario, nota de
    empresa, etc.) antes de ser fatiado em chunks para embedding.

    empresa_id = None -> conhecimento global (regras de negocio, validas
    para qualquer empresa). empresa_id preenchido -> conhecimento especifico
    daquela empresa (ex.: configuracao de LP, observacao recorrente).
    """

    __tablename__ = "documento"

    id = Column(Integer, primary_key=True, autoincrement=True)
    titulo = Column(String(255), nullable=False)
    dominio = Column(String(30), nullable=False, index=True)
    empresa_id = Column(Integer, nullable=True, index=True)
    conteudo_original = Column(Text, nullable=False)
    origem = Column(String(20), nullable=False, default="manual")
    hash = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
