"""
Ferramentas do agente da conciliacao de impostos.

Cada ferramenta responde em JSON compacto (listas limitadas, valores
arredondados) sobre os dados ja carregados -- nenhuma consulta externa alem
do RAG. O `quando_usar` de cada uma vira o mapa causa -> ferramenta do prompt.
"""
from collections import defaultdict
from dataclasses import dataclass

from services.agente.registro import Ferramenta, registrar
from services.impostos.dados import DadosImpostos, fmt_data, lanc_compacto, nota_compacta, norm_nf, num
from services.impostos.diagnostico import Diagnostico, periodo_texto, resumo_causa

DOMINIO = "impostos"
LIMITE_PADRAO = 15
LIMITE_MAX = 40


@dataclass
class CtxImpostos:
    dados: DadosImpostos
    diag: Diagnostico
    empresa_id: int | None = None


def _limite(entrada: dict) -> int:
    try:
        return max(1, min(int(entrada.get("limite") or LIMITE_PADRAO), LIMITE_MAX))
    except (TypeError, ValueError):
        return LIMITE_PADRAO


# ---------------------------------------------------------------- consultar_nota
def _consultar_nota(ctx: CtxImpostos, entrada: dict) -> dict:
    nf = norm_nf(entrada.get("nf"))
    dados = ctx.dados
    g = dados.sft.get(nf)
    lancs = dados.lancamentos_da_nf(nf)
    causas = [c.causa for c in ctx.diag.causas.values() if nf in c.nfs(dados)]
    return {
        "nf": nf,
        "sft": nota_compacta(g) if g else None,
        "razao": [lanc_compacto(dados, r) for r in lancs[:LIMITE_MAX]],
        "razao_soma": {"d": round(sum(r["d"] for r in lancs), 2), "c": round(sum(r["c"] for r in lancs), 2)},
        "causas": causas,
    }


registrar(DOMINIO, Ferramenta(
    nome="consultar_nota",
    descricao="Mostra tudo sobre uma NF nos dois lados: a nota no SFT (CFOP, TES, tipo de movimento, "
              "valor bruto e valor considerado pela regra, se casou) e todos os lançamentos dela na conta "
              "(débito, crédito, lote, LP, data, se casou).",
    quando_usar="para confirmar ou desempatar a causa de uma NF específica (valor_divergente, nf_fora_regra, "
                "nf_ausente_sft, sft_lado_oposto, estorno_anulado).",
    parametros={"nf": {"type": "string", "description": "Número da NF (com ou sem zeros à esquerda)."}},
    obrigatorios=("nf",),
    executar=_consultar_nota,
))


# ---------------------------------------------------------------- listar_causa
def _listar_causa(ctx: CtxImpostos, entrada: dict) -> dict:
    dados = ctx.dados
    c = ctx.diag.causas.get(str(entrada.get("causa") or ""))
    if c is None:
        return {"erro": "causa inexistente", "causas": list(ctx.diag.causas)}
    limite = _limite(entrada)
    if c.lado == "sft":
        itens = [nota_compacta(dados.sft[nf]) for nf in c.notas[:limite]]
        total = len(c.notas)
    else:
        itens = [lanc_compacto(dados, dados.razao[i]) for i in c.lancamentos[:limite]]
        total = len(c.lancamentos)
    return {"causa": c.causa, "valor": c.valor, "total": total, "itens": itens}


registrar(DOMINIO, Ferramenta(
    nome="listar_causa",
    descricao="Lista os lançamentos (lado razão) ou notas (lado SFT) classificados numa causa do diagnóstico.",
    quando_usar="para ver os registros de uma causa e achar padrão comum (mesmo LP, lote, CFOP, data).",
    parametros={
        "causa": {"type": "string", "description": "Chave da causa, ex.: valor_divergente."},
        "limite": {"type": "integer", "description": f"Máximo de itens (padrão {LIMITE_PADRAO}, máx. {LIMITE_MAX})."},
    },
    obrigatorios=("causa", "limite"),
    executar=_listar_causa,
))


# ---------------------------------------------------------------- regra_e_cargas
def _regra_e_cargas(ctx: CtxImpostos, entrada: dict) -> dict:
    dados = ctx.dados
    r = dados.regra
    cargas = {}
    for lado, params in (dados.cargas or {}).items():
        params = params or {}
        cargas[lado] = {k: v for k, v in params.items()
                        if v not in ("", None, [], "zzzzzz", "ZZZZZZ", "zzzzzzzz") and k != "data_base"}
    return {
        "regra": {
            "codigo": r.get("codigo"), "descricao": r.get("descricao"),
            "coluna_sft": r.get("coluna_valor"), "extra_saida": r.get("coluna_extra_saida"),
            "lado_razao": {"entrada": r.get("lado_entrada"), "saida": r.get("lado_saida"), "todos": r.get("lado_todos")},
            "tipo_mov_forcado": r.get("tipo_mov_forcado"),
            "filtros": r.get("filtros") or [], "filtros_entrada": r.get("filtros_entrada") or [],
            "filtros_saida": r.get("filtros_saida") or [], "observacao": r.get("observacao"),
        },
        "tela": {
            "tipo_mov": dados.resumo.get("tipo_mov") or "TODOS",
            "coluna_razao_usada": dados.coluna,
            "exportacao": dados.resumo.get("considerar_exportacao") or "",
        },
        "cargas": cargas,
        "periodos": periodo_texto(dados),
    }


registrar(DOMINIO, Ferramenta(
    nome="regra_e_cargas",
    descricao="Mostra a regra do imposto (coluna do SFT, lado do razão por tipo de movimento, filtros) "
              "e os parâmetros das cargas do razão e do SFT (período, lote, filial, tipo de movimento).",
    quando_usar="para lado_invertido, nf_fora_regra, periodo_cargas_diferente, fora_periodo_sft, "
                "sft_fora_periodo_razao e quando suspeitar de filtro de lote/filial na carga.",
    parametros={},
    obrigatorios=(),
    executar=_regra_e_cargas,
))


# ---------------------------------------------------------------- totais_por
_AGRUPAMENTOS = ("lp", "lote", "dia", "cfop", "tipo_mov")


def _totais_por(ctx: CtxImpostos, entrada: dict) -> dict:
    dados = ctx.dados
    por = entrada.get("agrupar_por")
    so_nao_casados = bool(entrada.get("somente_nao_casados"))
    grupos: dict[str, dict] = defaultdict(lambda: {"qtd": 0, "d": 0.0, "c": 0.0, "sft": 0.0})

    if por in ("lp", "lote", "dia"):
        for r in dados.razao:
            if so_nao_casados and r["m"] is not False:
                continue
            chave = r["lp"] if por == "lp" else r["lote"] if por == "lote" else fmt_data(r["dt"])
            g = grupos[chave or "?"]
            g["qtd"] += 1
            g["d"] = round(g["d"] + r["d"], 2)
            g["c"] = round(g["c"] + r["c"], 2)
    elif por in ("cfop", "tipo_mov"):
        for g_nf in dados.sft.values():
            if not g_nf["na_regra"] or (so_nao_casados and g_nf["m"]):
                continue
            chaves = g_nf["cfop"] if por == "cfop" else g_nf["tm"]
            chave = "/".join(sorted(chaves)) or "?"
            g = grupos[chave]
            g["qtd"] += 1
            g["sft"] = round(g["sft"] + g_nf["v"], 2)
    else:
        return {"erro": f"agrupar_por deve ser um de {list(_AGRUPAMENTOS)}"}

    linhas = sorted(grupos.items(), key=lambda kv: -(abs(kv[1]["d"]) + abs(kv[1]["c"]) + abs(kv[1]["sft"])))
    return {
        "agrupar_por": por,
        "grupos": [{"chave": k, **{c: v for c, v in g.items() if v}} for k, g in linhas[:LIMITE_MAX]],
        "mais_grupos": max(0, len(linhas) - LIMITE_MAX),
    }


registrar(DOMINIO, Ferramenta(
    nome="totais_por",
    descricao="Totais agrupados: razão por lp, lote ou dia (débito/crédito); SFT da regra por cfop ou tipo_mov.",
    quando_usar="para localizar onde a diferença se concentra (um LP, lote, dia ou CFOP) antes de concluir "
                "causas de configuração.",
    parametros={
        "agrupar_por": {"type": "string", "enum": list(_AGRUPAMENTOS)},
        "somente_nao_casados": {"type": "boolean", "description": "true = só o que não casou."},
    },
    obrigatorios=("agrupar_por", "somente_nao_casados"),
    executar=_totais_por,
))


# ---------------------------------------------------------------- buscar_lancamentos
def _buscar_lancamentos(ctx: CtxImpostos, entrada: dict) -> dict:
    dados = ctx.dados
    valor = entrada.get("valor")
    texto = str(entrada.get("texto") or "").strip().upper()
    lp = str(entrada.get("lp") or "").strip()
    tolerancia = num(entrada.get("tolerancia")) or 0.01
    achados = []
    for r in dados.razao:
        if valor not in (None, "") and not any(abs(v - num(valor)) <= tolerancia for v in (r["d"], r["c"])):
            continue
        if texto and texto not in r["h"].upper():
            continue
        if lp and not r["lp"].startswith(lp):
            continue
        achados.append(r)
    sft = []
    if valor not in (None, ""):
        sft = [nota_compacta(g) for g in dados.sft.values()
               if any(abs(v - num(valor)) <= tolerancia for v in (g["v"], g["bruto"]))][:10]
    return {
        "total": len(achados),
        "razao": [lanc_compacto(dados, r) for r in achados[:LIMITE_PADRAO]],
        "sft_com_mesmo_valor": sft,
    }


registrar(DOMINIO, Ferramenta(
    nome="buscar_lancamentos",
    descricao="Procura lançamentos do razão por valor (débito ou crédito), trecho do histórico e/ou LP; "
              "quando informa valor, também lista notas do SFT com esse valor de imposto.",
    quando_usar="para sem_nf (achar a nota pelo valor), nf_ausente_sft (NF digitada diferente) e "
                "sft_nao_contabilizada (lançamento com outro número de NF).",
    parametros={
        "valor": {"type": ["number", "null"], "description": "Valor a procurar (ou null)."},
        "texto": {"type": "string", "description": "Trecho do histórico (ou vazio)."},
        "lp": {"type": "string", "description": "Prefixo do LP, ex.: 610 ou 610-003 (ou vazio)."},
        "tolerancia": {"type": ["number", "null"], "description": "Tolerância do valor (padrão 0,01)."},
    },
    obrigatorios=("valor", "texto", "lp", "tolerancia"),
    executar=_buscar_lancamentos,
))


# ---------------------------------------------------------------- buscar_conhecimento
def _buscar_conhecimento(ctx: CtxImpostos, entrada: dict) -> dict:
    from services.ia_service import _buscar_conhecimento as buscar

    pergunta = str(entrada.get("pergunta") or "").strip()
    if not pergunta:
        return {"erro": "pergunta vazia"}
    texto, fontes = buscar(DOMINIO, ctx.empresa_id, pergunta)
    return {"fontes": fontes, "trechos": texto[:3000]}


registrar(DOMINIO, Ferramenta(
    nome="buscar_conhecimento",
    descricao="Busca na base de conhecimento (regras gerais e particularidades da empresa) sobre impostos, "
              "LPs e configuração.",
    quando_usar="só quando a causa depender de particularidade da empresa (LP específico, conta, rotina) que "
                "não está nos dados nem no guia do prompt.",
    parametros={"pergunta": {"type": "string"}},
    obrigatorios=("pergunta",),
    executar=_buscar_conhecimento,
))


# ---------------------------------------------------------------- conclusao (estruturada)
CONCLUSAO = {
    "name": "concluir_analise",
    "description": "Encerra a análise com o resultado estruturado. Chame exatamente uma vez, no fim.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["resumo", "causas"],
        "properties": {
            "resumo": {"type": "string", "description": "1 a 2 frases: o que explica a diferença."},
            "causas": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["causa", "titulo", "explicacao", "acao", "nfs", "valor"],
                    "properties": {
                        "causa": {"type": "string", "description": "Chave da causa do diagnóstico."},
                        "titulo": {"type": "string"},
                        "explicacao": {"type": "string", "description": "1 frase com o fato apurado."},
                        "acao": {"type": "string", "description": "O que o usuário deve fazer (1 frase)."},
                        "nfs": {"type": "array", "items": {"type": "string"}, "description": "Até 10 NFs."},
                        "valor": {"type": "number"},
                    },
                },
            },
        },
    },
}


def ficha_inicial(ctx: CtxImpostos) -> dict:
    """Mensagem inicial ao modelo: so' o resumo do caso e do diagnostico."""
    d = ctx.dados
    r = d.resumo
    return {
        "conta": d.contexto.get("conta_contabil"),
        "imposto": d.regra.get("descricao") or r.get("campo_imposto_label"),
        "tipo_mov": r.get("tipo_mov") or "TODOS",
        "coluna_razao": d.coluna,
        "totais": {k: r.get(k) for k in ("total_debito_razao", "total_credito_razao", "total_lancamento_razao",
                                          "total_sft", "diferenca", "qtd_so_razao", "qtd_so_sft", "qtd_matched")},
        "periodos": periodo_texto(d),
        "diagnostico": [resumo_causa(d, c) for c in ctx.diag.ordenadas()],
    }

