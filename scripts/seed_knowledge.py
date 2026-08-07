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
from services import documento_service  # noqa: E402

_KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"

# arquivo -> (titulo, dominio) -- conhecimento global (empresa_id=None)
_ARQUIVOS: dict[str, tuple[str, str]] = {
    "pre_conferencia.md": ("Pré-Conferência CT2 x SFT", "fiscal"),
    "nota_sft.md": ("Diagnóstico de nota SFT individual", "nota_sft"),
    "financeiro.md": ("Conciliação Financeira (A Receber / A Pagar)", "financeiro"),
    "bancario.md": ("Conciliação Bancária", "bancario"),
    "estoque.md": ("Conciliação de Estoque (Kardex x Razão)", "estoque"),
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
            documento = documento_service.criar_documento(
                db, titulo=titulo, dominio=dominio, conteudo=conteudo, empresa_id=None, origem="arquivo"
            )
            print(f"[OK] {nome_arquivo} -> documento id={documento.id} dominio={dominio}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
