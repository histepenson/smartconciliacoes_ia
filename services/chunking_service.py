"""
Chunking de documentos markdown para o RAG. Funcao pura, sem I/O -- primeiro
divide por secoes de segundo nivel (##), que ja e' como REGRAS_NEGOCIO.md e
os arquivos de knowledge/ estao organizados; se uma secao ficar grande
demais para um embedding coerente, subdivide por tamanho fixo com
sobreposicao (para nao cortar uma ideia sem nenhum contexto do pedaco
anterior).
"""
import re

_HEADER_RE = re.compile(r"^##\s+.*$", re.MULTILINE)
_MAX_CHUNK_CHARS = 2000
_OVERLAP_CHARS = 200


def dividir_em_chunks(conteudo: str) -> list[str]:
    secoes = _dividir_por_headers(conteudo)
    chunks: list[str] = []
    for secao in secoes:
        secao = secao.strip()
        if not secao:
            continue
        if len(secao) <= _MAX_CHUNK_CHARS:
            chunks.append(secao)
        else:
            chunks.extend(_dividir_por_tamanho(secao))
    return chunks or ([conteudo.strip()] if conteudo.strip() else [])


def _dividir_por_headers(conteudo: str) -> list[str]:
    posicoes = [m.start() for m in _HEADER_RE.finditer(conteudo)]
    if not posicoes:
        return [conteudo]

    blocos = []
    preambulo = conteudo[: posicoes[0]].strip()
    if preambulo:
        blocos.append(preambulo)

    for i, pos in enumerate(posicoes):
        fim = posicoes[i + 1] if i + 1 < len(posicoes) else len(conteudo)
        blocos.append(conteudo[pos:fim])

    return blocos


def _dividir_por_tamanho(texto: str) -> list[str]:
    blocos = []
    inicio = 0
    tamanho_total = len(texto)
    while inicio < tamanho_total:
        fim = min(inicio + _MAX_CHUNK_CHARS, tamanho_total)
        blocos.append(texto[inicio:fim])
        if fim == tamanho_total:
            break
        inicio = fim - _OVERLAP_CHARS
    return blocos
