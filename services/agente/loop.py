"""
Loop de tool use com o Claude (Anthropic SDK), generico por dominio.

- Ferramentas do dominio vem de services/agente/registro.py.
- A resposta final e' sempre estruturada: o modelo encerra chamando a
  ferramenta de conclusao do dominio (schema estrito) -- nada de texto livre
  para parsear.
- Economia de tokens: system + ferramentas ficam em cache (cache_control no
  system, que vem depois das tools no prefixo); resultados das ferramentas
  vao em JSON compacto; numero de passos limitado.
"""
import json
import logging
from typing import Any

from core.config import settings
from services.agente import registro

logger = logging.getLogger(__name__)


def _json(valor: Any) -> str:
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"), default=str)


def disponivel() -> bool:
    return bool(settings.ANTHROPIC_API_KEY)


def executar(
    dominio: str,
    system: str,
    mensagem_inicial: str,
    ctx: Any,
    conclusao: dict,
) -> tuple[dict | None, dict]:
    """
    Roda o agente. `conclusao` e' a definicao (tool) da ferramenta de
    encerramento; quando o modelo a chama, o input dela e' o resultado.

    Retorna (resultado_ou_None, uso) -- uso traz passos/tokens para log.
    """
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    ferramentas = {f.nome: f for f in registro.ferramentas(dominio)}
    tools = [f.definicao() for f in ferramentas.values()] + [conclusao]
    nome_conclusao = conclusao["name"]

    messages: list[dict] = [{"role": "user", "content": mensagem_inicial}]
    uso = {"passos": 0, "entrada": 0, "cache_lido": 0, "saida": 0, "ferramentas": []}

    for passo in range(settings.IA_AGENTE_MAX_PASSOS):
        ultimo = passo == settings.IA_AGENTE_MAX_PASSOS - 1
        if ultimo:
            # Ultima volta: pede para concluir com o que ja tem.
            messages.append({
                "role": "system",
                "content": f"Limite de consultas atingido. Chame {nome_conclusao} agora com o que já apurou.",
            })
        resposta = client.beta.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": settings.IA_AGENTE_EFFORT},
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=tools,
            messages=messages,
        )
        uso["passos"] = passo + 1
        uso["entrada"] += resposta.usage.input_tokens or 0
        uso["cache_lido"] += resposta.usage.cache_read_input_tokens or 0
        uso["saida"] += resposta.usage.output_tokens or 0

        if resposta.stop_reason == "refusal":
            logger.warning("[AGENTE %s] recusa do modelo: %s", dominio, resposta.stop_details)
            return None, uso

        messages.append({"role": "assistant", "content": resposta.content})
        chamadas = [b for b in resposta.content if b.type == "tool_use"]
        if not chamadas:
            # Respondeu em texto sem concluir: pede a conclusao estruturada.
            messages.append({"role": "user", "content": f"Encerre chamando {nome_conclusao}."})
            continue

        resultados = []
        conclusao_input = None
        for chamada in chamadas:
            uso["ferramentas"].append(chamada.name)
            if chamada.name == nome_conclusao:
                conclusao_input = chamada.input
                resultados.append({"type": "tool_result", "tool_use_id": chamada.id, "content": "ok"})
                continue
            ferramenta = ferramentas.get(chamada.name)
            try:
                if ferramenta is None:
                    raise ValueError(f"ferramenta desconhecida: {chamada.name}")
                saida = _json(ferramenta.executar(ctx, chamada.input or {}))
                resultados.append({"type": "tool_result", "tool_use_id": chamada.id, "content": saida})
            except Exception as e:  # erro vira resultado para o modelo seguir
                logger.warning("[AGENTE %s] erro em %s: %s", dominio, chamada.name, e)
                resultados.append({
                    "type": "tool_result", "tool_use_id": chamada.id,
                    "content": f"erro: {e}", "is_error": True,
                })

        if conclusao_input is not None:
            logger.info("[AGENTE %s] concluido: %s", dominio, uso)
            return conclusao_input, uso
        messages.append({"role": "user", "content": resultados})

    logger.warning("[AGENTE %s] sem conclusao apos %s passos", dominio, uso["passos"])
    return None, uso
