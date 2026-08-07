"""
Geracao de embeddings para o RAG. Reaproveita o mesmo provedor (OpenAI) ja
usado em services/ia_service.py para a explicacao em linguagem natural --
evita adicionar um segundo SDK/credencial so' para isso.
"""
from core.config import settings


def gerar_embedding(texto: str) -> list[float]:
    """Gera o vetor de embedding de um texto. Levanta excecao se OPENAI_API_KEY
    nao estiver configurada -- quem chama decide como lidar (o RAG some
    graciosamente do fluxo, igual a explicacao via IA hoje)."""
    from openai import OpenAI

    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    resposta = client.embeddings.create(model=settings.EMBEDDING_MODEL, input=texto)
    return resposta.data[0].embedding


def gerar_embeddings_lote(textos: list[str]) -> list[list[float]]:
    """Mesmo que gerar_embedding, mas em uma unica chamada para varios chunks
    (ingestao de documento -- evita 1 request por chunk)."""
    if not textos:
        return []
    from openai import OpenAI

    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    resposta = client.embeddings.create(model=settings.EMBEDDING_MODEL, input=textos)
    return [item.embedding for item in resposta.data]
