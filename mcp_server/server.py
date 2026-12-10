"""
Servidor MCP do smartconciliacoes_ia -- expoe a base de conhecimento do RAG
(documento/chunk) como tools, para que o Claude possa curar/alimentar o
conhecimento que o botao "Analisar com IA" usa (adicionar regra de negocio,
listar o que ja esta indexado, testar uma busca antes de confiar nela, etc.).

Roda via stdio (uso local, dentro do Claude Code). Nao expoe rede -- conecta
direto no Postgres dedicado via DATABASE_URL do .env deste repo.

Registro no Claude Code (a partir da raiz deste repo):
    claude mcp add smartconciliacoes-ia -- <caminho-do-venv>/python -m mcp_server.server
"""
import sys
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from db import SessionLocal  # noqa: E402
from services import documento_service, rag_service  # noqa: E402

Dominio = Literal["fiscal", "financeiro", "bancario", "estoque", "impostos", "nota_sft", "folha", "leasing"]

mcp = FastMCP("smartconciliacoes-ia", streamable_http_path="/")


def _sessao():
    if SessionLocal is None:
        raise RuntimeError(
            "DATABASE_URL nao configurada neste ambiente -- configure no .env do "
            "smartconciliacoes_ia antes de usar as tools de conhecimento."
        )
    return SessionLocal()


@mcp.tool()
def listar_documentos(dominio: Dominio | None = None, empresa_id: int | None = None) -> list[dict]:
    """Lista os documentos ja indexados na base de conhecimento (RAG), com filtro opcional por dominio e empresa."""
    db = _sessao()
    try:
        documentos = documento_service.listar_documentos(db, dominio=dominio, empresa_id=empresa_id)
        return [
            {
                "id": d.id,
                "titulo": d.titulo,
                "dominio": d.dominio,
                "empresa_id": d.empresa_id,
                "origem": d.origem,
                "tamanho_caracteres": len(d.conteudo_original),
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in documentos
        ]
    finally:
        db.close()


@mcp.tool()
def adicionar_documento(
    titulo: str, dominio: Dominio, conteudo: str, empresa_id: int | None = None
) -> dict:
    """Adiciona um novo documento a base de conhecimento (regra de negocio, glossario, nota de empresa, etc.).

    empresa_id=None indica conhecimento global (vale para qualquer empresa); preencher
    empresa_id indica conhecimento especifico daquela empresa (ex.: configuracao de LP,
    observacao recorrente). O conteudo e' automaticamente dividido em chunks e embedado.
    """
    db = _sessao()
    try:
        documento = documento_service.criar_documento(
            db, titulo=titulo, dominio=dominio, conteudo=conteudo, empresa_id=empresa_id, origem="manual"
        )
        return {"id": documento.id, "titulo": documento.titulo, "dominio": documento.dominio}
    finally:
        db.close()


@mcp.tool()
def remover_documento(documento_id: int) -> dict:
    """Remove um documento (e seus chunks) da base de conhecimento."""
    db = _sessao()
    try:
        removido = documento_service.remover_documento(db, documento_id)
        return {"removido": removido}
    finally:
        db.close()


@mcp.tool()
def reindexar_documento(documento_id: int) -> dict:
    """Refaz o chunking/embedding de um documento existente (ex.: apos mudar a estrategia de chunking)."""
    db = _sessao()
    try:
        documento = documento_service.reindexar_documento(db, documento_id)
        if documento is None:
            return {"encontrado": False}
        return {"encontrado": True, "id": documento.id, "titulo": documento.titulo}
    finally:
        db.close()


@mcp.tool()
def buscar_conhecimento(
    query: str, dominio: Dominio, empresa_id: int | None = None, top_k: int = 5
) -> dict:
    """Testa o retrieval do RAG: busca os chunks mais relevantes para uma consulta e dominio,
    sem precisar rodar o endpoint completo de analise de divergencia. Util para validar se
    um documento recem-adicionado esta sendo encontrado corretamente."""
    db = _sessao()
    try:
        contexto, fontes = rag_service.buscar_contexto(db, dominio, empresa_id, query, top_k=top_k)
        return {"contexto": contexto, "fontes": fontes}
    finally:
        db.close()


if __name__ == "__main__":
    mcp.run()
