"""
Analise com IA da conciliacao de impostos.

Fluxo:
1. monta os dados (services/impostos/dados.py) e roda o diagnostico
   deterministico (services/impostos/diagnostico.py) -- sempre;
2. se houver ANTHROPIC_API_KEY, o agente (Claude + ferramentas do registro
   "impostos") investiga os casos e conclui de forma estruturada;
3. sem chave, ou se o agente falhar, devolve o diagnostico deterministico.

A resposta segue o contrato do /v1/analise/divergencia (diagnostico.motivos +
explicacao) para a tela atual renderizar sem mudanca, e traz `analise` com o
resultado estruturado completo.
"""
import json
import logging

from services.agente import loop, registro
from services.impostos import ferramentas  # noqa: F401  (registra as ferramentas)
from services.impostos.dados import lanc_compacto, montar, nota_compacta
from services.impostos.diagnostico import TITULOS, diagnosticar
from services.impostos.ferramentas import CONCLUSAO, DOMINIO, CtxImpostos, ficha_inicial

logger = logging.getLogger(__name__)

_GUIA = """Você é a IA Smart Conciliações, especialista em conciliação de impostos do Protheus (TOTVS).
A conciliação confronta o razão contábil de uma conta de imposto (CT2) com o livro fiscal (SFT), nota a nota.
Escreva em português do Brasil, com acentos, técnico e direto.

COMO TRABALHAR
1. A mensagem inicial traz o caso e o diagnóstico determinístico (causas já calculadas em Python, com valores e NFs).
   Os valores do diagnóstico estão corretos: não recalcule nem invente números, NFs, LPs ou contas.
2. Use as ferramentas só para confirmar, desempatar ou achar a ação certa. Prefira poucas chamadas;
   chame várias de uma vez quando forem independentes. Não consulte o que o diagnóstico já responde.
3. Encerre SEMPRE chamando concluir_analise, uma única vez. Uma entrada por causa relevante, da maior para a
   menor; causas globais (lado_invertido, periodo_cargas_diferente) vêm primeiro, pois explicam as demais.

MAPA DE FERRAMENTAS
{mapa}

CONHECIMENTO DO DOMÍNIO
- Lado do razão por imposto vem do cadastro de regras (admin). Padrão: ICMS/IPI/PIS/COFINS/ST entrada = débito
  (crédito a recuperar), saída = crédito (a recolher). INSS retido: entrada = crédito, saída = débito.
  ISS: entrada e saída = crédito (obrigação a recolher); valor = FT_VALICM das notas com FT_CODISS preenchido;
  retido quando FT_RECISS = 1 (vem de A1_RECISS/A2_RECISS). DIFAL entrada é sempre crédito.
- Emissão x estorno: o LP de emissão (ex.: 610) lança a nota; o LP de exclusão/cancelamento (ex.: 630) estorna no
  lado oposto. Nota cancelada não fica no SFT, então o par não casa: é diferença legítima, o saldo se anula.
  Ação: nenhuma correção; apenas confirmar que o estorno está no mesmo período.
- Período: razão e SFT precisam ser carregados com o mesmo período; lançamento ou nota fora do período do outro
  lado gera diferença falsa. Ação: recarregar com o mesmo período.
- Lote: a carga do razão pode filtrar lotes (vários separados por vírgula; vazio = todos). Nota sem lançamento
  pode estar em lote não carregado. Ação: recarregar o razão sem filtro de lote ou incluir o lote.
- Tipo de movimento: a tela filtra Entrada/Saída; a regra pode forçar. Nota fora do tipo não entra na regra.
- Nota sem lançamento na conta: contabilização off-line pendente (CTBANFE/CTBANFS), LP sem esta conta, ou TES que
  não contabiliza o imposto. Ação: verificar a contabilização da nota no Protheus.
- Valor divergente: alíquota/base diferente, item da nota sem o imposto, nota complementar ou lançamento manual.
- CT2_KEY traz filial + NF + série + cliente/fornecedor; histórico costuma trazer "NF.<número>".

FORMATO DA CONCLUSÃO
- resumo: 1 a 2 frases dizendo o que explica a diferença total.
- cada causa: explicacao (1 frase com o fato), acao (1 frase com o que fazer), nfs (até 10), valor (do diagnóstico).
- Não repita a mesma informação entre causas. Sem saudações, sem hipóteses vagas."""


def _system() -> str:
    return _GUIA.format(mapa=registro.mapa_texto(DOMINIO))


def _motivo(causa: str, titulo: str, descricao: str, valor: float, registros: list) -> dict:
    return {"causa": titulo or TITULOS.get(causa, causa), "descricao": descricao,
            "registros_afetados": registros, "valor_total_impactado": round(float(valor or 0), 2)}


def _registros_da_causa(ctx: CtxImpostos, chave: str) -> list:
    c = ctx.diag.causas.get(chave)
    if c is None:
        return []
    d = ctx.dados
    if c.lado == "sft":
        return [nota_compacta(d.sft[nf]) for nf in c.notas]
    return [lanc_compacto(d, d.razao[i]) for i in c.lancamentos]


def _resposta_deterministica(ctx: CtxImpostos) -> dict:
    motivos = []
    for c in ctx.diag.ordenadas():
        nfs = c.nfs(ctx.dados)
        lista = f" NFs: {', '.join(nfs[:10])}{'…' if len(nfs) > 10 else ''}." if nfs else ""
        motivos.append(_motivo(c.causa, c.titulo, c.descricao + lista, c.valor, _registros_da_causa(ctx, c.causa)))
    return {"motivos": motivos, "explicacao": None, "analise": None}


def _resposta_agente(ctx: CtxImpostos, conclusao: dict) -> dict:
    motivos = []
    for item in conclusao.get("causas") or []:
        nfs = [str(n) for n in (item.get("nfs") or [])][:10]
        descricao = (item.get("explicacao") or "").strip()
        if item.get("acao"):
            descricao += f"\nAção: {item['acao'].strip()}"
        if nfs:
            descricao += f"\nNFs: {', '.join(nfs)}"
        motivos.append(_motivo(item.get("causa", ""), item.get("titulo", ""), descricao,
                               item.get("valor", 0), _registros_da_causa(ctx, item.get("causa", ""))))
    return {"motivos": motivos, "explicacao": (conclusao.get("resumo") or "").strip() or None, "analise": conclusao}


def analisar(payload: dict) -> dict:
    dados = montar(payload)
    ctx = CtxImpostos(dados=dados, diag=diagnosticar(dados), empresa_id=payload.get("empresa_id"))

    resposta = _resposta_deterministica(ctx)
    uso = None
    if payload.get("usar_ia", True) and loop.disponivel() and ctx.diag.causas:
        try:
            conclusao, uso = loop.executar(
                dominio=DOMINIO,
                system=_system(),
                mensagem_inicial=json.dumps(ficha_inicial(ctx), ensure_ascii=False, separators=(",", ":"), default=str),
                ctx=ctx,
                conclusao=CONCLUSAO,
            )
            if conclusao:
                resposta = _resposta_agente(ctx, conclusao)
        except Exception:
            logger.exception("[IMPOSTOS] agente falhou -- usando diagnostico deterministico")

    d = dados.resumo
    return {
        "diagnostico": {
            "motivos": resposta["motivos"],
            "valor_total_nao_conciliado_a": round(sum(dados.valor_lado(r) for r in dados.razao if r["m"] is False), 2),
            "valor_total_nao_conciliado_b": round(sum(g["v"] for g in dados.sft.values() if g["na_regra"] and not g["m"]), 2),
        },
        "explicacao": resposta["explicacao"] or (
            "Sem divergências a explicar." if not ctx.diag.causas else None),
        "analise": resposta["analise"],
        "uso": uso,
        "fontes": [],
        "diferenca": d.get("diferenca"),
    }
