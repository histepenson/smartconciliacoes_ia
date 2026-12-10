"""
Ingestao inicial da base de conhecimento (knowledge/*.md) no RAG. Idempotente
-- documento_service.criar_documento ja ignora conteudo identico ja indexado,
entao rodar este script de novo (ex.: apos redeploy) nao duplica embeddings.

Uso: python scripts/seed_knowledge.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db import SessionLocal  # noqa: E402
from models import Documento  # noqa: E402
from services import documento_service  # noqa: E402

_KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"

# arquivo -> (titulo, dominio) -- conhecimento global (empresa_id=None)
_ARQUIVOS: dict[str, tuple[str, str]] = {
    "pre_conferencia.md": ("Pré-Conferência CT2 x SFT", "fiscal"),
    "nota_sft.md": ("Diagnóstico de nota SFT individual", "nota_sft"),
    "financeiro.md": ("Conciliação de Fornecedores e Clientes (A Pagar / A Receber)", "financeiro"),
    "bancario.md": ("Conciliação Bancária", "bancario"),
    "estoque.md": ("Conciliação de Estoque (Kardex x Razão)", "estoque"),
    "impostos.md": ("Conciliação de Impostos (Razão x SFT)", "impostos"),
    "folha.md": ("Conferência da Folha", "folha"),
    "leasing.md": ("Conferência de Leasing (BBC)", "leasing"),
}


def main() -> None:
    if SessionLocal is None:
        raise SystemExit("DATABASE_URL nao configurada -- nao ha onde ingerir.")

    db = SessionLocal()
    try:
        for nome_arquivo, (titulo, dominio) in _ARQUIVOS.items():
            caminho = _KNOWLEDGE_DIR / nome_arquivo
            if not caminho.exists():
                print(f"[SKIP] {nome_arquivo} nao encontrado em knowledge/")
                continue
            conteudo = caminho.read_text(encoding="utf-8")
            # Versao anterior do mesmo arquivo (mesmo dominio, global, origem
            # "arquivo") com conteudo diferente: remove antes de ingerir, para o
            # RAG nao ficar com o texto velho e o novo ao mesmo tempo. Documentos
            # adicionados por outra origem (MCP/tela) nao sao tocados.
            novo_hash = documento_service._hash_conteudo(conteudo)
            antigos = db.query(Documento).filter(
                Documento.dominio == dominio, Documento.empresa_id.is_(None),
                Documento.origem == "arquivo", Documento.hash != novo_hash,
            ).all()
            for antigo in antigos:
                documento_service.remover_documento(db, antigo.id)
                print(f"[DEL] versao anterior id={antigo.id} ({antigo.titulo})")
            documento = documento_service.criar_documento(
                db, titulo=titulo, dominio=dominio, conteudo=conteudo, empresa_id=None, origem="arquivo"
            )
            print(f"[OK] {nome_arquivo} -> documento id={documento.id} dominio={dominio}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
