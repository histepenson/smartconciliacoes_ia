"""
CRUD REST da base de conhecimento (RAG) -- mesmas operacoes do servidor MCP
(mcp_server/server.py), expostas via HTTP para uso programatico (ex.: uma
automacao futura empurrando conhecimento especifico de uma empresa sem
depender de uma sessao interativa do Claude Code).
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db import get_db
from middleware.auth import verificar_api_key
from services import documento_service, rag_service

router = APIRouter(
    prefix="/v1/conhecimento", tags=["Base de Conhecimento (RAG)"], dependencies=[Depends(verificar_api_key)]
)

Dominio = Literal["fiscal", "financeiro", "bancario", "estoque", "impostos", "nota_sft", "folha", "leasing"]


class DocumentoCreate(BaseModel):
    titulo: str
    dominio: Dominio
    conteudo: str
    empresa_id: int | None = None


class DocumentoOut(BaseModel):
    id: int
    titulo: str
    dominio: str
    empresa_id: int | None
    origem: str


class BuscaRequest(BaseModel):
    query: str
    dominio: Dominio
    empresa_id: int | None = None
    top_k: int = 5


@router.get("/documentos", response_model=list[DocumentoOut])
def listar(dominio: Dominio | None = None, empresa_id: int | None = None, db: Session = Depends(get_db)):
    return documento_service.listar_documentos(db, dominio=dominio, empresa_id=empresa_id)


@router.post("/documentos", response_model=DocumentoOut)
def criar(body: DocumentoCreate, db: Session = Depends(get_db)):
    return documento_service.criar_documento(
        db, titulo=body.titulo, dominio=body.dominio, conteudo=body.conteudo, empresa_id=body.empresa_id
    )


@router.delete("/documentos/{documento_id}")
def remover(documento_id: int, db: Session = Depends(get_db)):
    removido = documento_service.remover_documento(db, documento_id)
    if not removido:
        raise HTTPException(404, "Documento nao encontrado")
    return {"removido": True}


@router.post("/documentos/{documento_id}/reindexar", response_model=DocumentoOut)
def reindexar(documento_id: int, db: Session = Depends(get_db)):
    documento = documento_service.reindexar_documento(db, documento_id)
    if not documento:
        raise HTTPException(404, "Documento nao encontrado")
    return documento


@router.post("/buscar")
def buscar(body: BuscaRequest, db: Session = Depends(get_db)):
    contexto, fontes = rag_service.buscar_contexto(db, body.dominio, body.empresa_id, body.query, top_k=body.top_k)
    return {"contexto": contexto, "fontes": fontes}
