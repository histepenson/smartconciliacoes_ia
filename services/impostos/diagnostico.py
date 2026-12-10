"""
Diagnostico deterministico da conciliacao de impostos (Razao x SFT).

Classifica cada lancamento do razao e cada nota do SFT que nao casou numa
causa objetiva, a partir dos dados completos (DadosImpostos). O calculo e'
todo em Python -- o agente so' investiga casos ambiguos e redige.

Causas (chave -> significado):
  Lado do razao (lancamentos sem nota casada)
    estorno_anulado      a mesma NF tem lancamento no lado oposto com o mesmo
                         valor (emissao + estorno, tipico de nota cancelada/excluida)
    fora_periodo_sft     data do lancamento fora do periodo carregado do SFT
    nf_ausente_sft       a NF nao existe no SFT carregado
    nf_fora_regra        a NF existe no SFT mas a regra do imposto a excluiu
                         (tipo de movimento, filtros CODISS/RECISS, exportacao)
    nf_ja_casada         a NF ja casou com outro lancamento (duplicidade/complemento)
    nf_dividida          varios lancamentos da NF somam o valor do SFT
    arredondamento       diferenca de ate R$ 1,00 para o SFT
    valor_divergente     NF no SFT com valor de imposto diferente
    sem_nf               nao foi possivel identificar a NF do lancamento
  Lado do SFT (notas sem lancamento casado)
    sft_lado_oposto      a NF so' aparece no razao no lado oposto (debito x credito)
    sft_fora_periodo_razao  data da nota fora do periodo carregado do razao
    sft_nao_contabilizada   a NF nao tem nenhum lancamento nesta conta
  Globais
    lado_invertido       o total do SFT bate com o lado oposto do razao
    periodo_cargas_diferente  razao e SFT carregados com periodos diferentes
"""
from dataclasses import dataclass, field

from services.impostos.dados import DadosImpostos, fmt_data

TOLERANCIA = 0.01
ARREDONDAMENTO = 1.00

TITULOS = {
    "estorno_anulado": "Emissão e estorno da mesma nota",
    "fora_periodo_sft": "Lançamento fora do período do SFT",
    "nf_ausente_sft": "Nota não existe no SFT",
    "nf_fora_regra": "Nota excluída pela regra do imposto",
    "nf_ja_casada": "Nota já casada com outro lançamento",
    "nf_dividida": "Nota lançada em várias partes",
    "arredondamento": "Diferença de arredondamento",
    "valor_divergente": "Valor do imposto diferente do SFT",
    "sem_nf": "Lançamento sem nota identificável",
    "sft_lado_oposto": "Nota lançada no lado oposto do razão",
    "sft_fora_periodo_razao": "Nota fora do período do razão",
    "sft_nao_contabilizada": "Nota sem lançamento nesta conta",
    "lado_invertido": "Lado do razão invertido na regra",
    "periodo_cargas_diferente": "Razão e SFT com períodos diferentes",
}


@dataclass
class Causa:
    causa: str
    descricao: str
    lado: str                       # "razao", "sft" ou "global"
    valor: float = 0.0
    lancamentos: list[int] = field(default_factory=list)   # indices em dados.razao
    notas: list[str] = field(default_factory=list)         # NFs (chave de dados.sft)

    @property
    def titulo(self) -> str:
        return TITULOS.get(self.causa, self.causa)

    def nfs(self, dados: DadosImpostos) -> list[str]:
        vistas: list[str] = []
        for nf in [dados.razao[i]["nf"] for i in self.lancamentos] + self.notas:
            if nf and nf not in vistas:
                vistas.append(nf)
        return vistas


@dataclass
class Diagnostico:
    causas: dict[str, Causa] = field(default_factory=dict)

    def adicionar(self, causa: str, lado: str, valor: float, descricao: str = "",
                  lancamento: int | None = None, nota: str | None = None) -> None:
        c = self.causas.setdefault(causa, Causa(causa=causa, descricao=descricao, lado=lado))
        c.valor = round(c.valor + valor, 2)
        if lancamento is not None and lancamento not in c.lancamentos:
            c.lancamentos.append(lancamento)
        if nota is not None and nota not in c.notas:
            c.notas.append(nota)

    def ordenadas(self) -> list[Causa]:
        return sorted(self.causas.values(), key=lambda c: (c.lado == "global", -abs(c.valor)))


def _passa(valores: set[str], filtro: dict) -> bool:
    """Mesmo criterio do imposto_regra_service._passa_filtro, sobre os valores da nota."""
    op = filtro.get("operador")
    alvo = str(filtro.get("valor") or "").strip()
    if op == "preenchido":
        return bool(valores)
    if op == "vazio":
        return not valores
    if op == "igual":
        return alvo in valores
    if op == "diferente":
        return alvo not in valores
    return True


def _motivo_fora_regra(dados: DadosImpostos, g: dict) -> str:
    motivos = []
    tipo_mov = (dados.resumo.get("tipo_mov") or "").upper()
    papeis = {"ENTRADA" if t.upper().startswith("E") else "SAIDA" for t in g["tm"]}
    if tipo_mov and tipo_mov not in papeis:
        motivos.append(f"tipo de movimento {'/'.join(sorted(g['tm']))} (tela: {tipo_mov})")
    if g["est"] == {"EX"} and (dados.resumo.get("considerar_exportacao") or "").upper() == "NAO":
        motivos.append("nota de exportação (tela sem exportação)")
    filtros = list(dados.regra.get("filtros") or [])
    for papel in papeis:
        filtros += dados.regra.get(f"filtros_{papel.lower()}") or []
    for f in filtros:
        campo = str(f.get("campo") or "").lower().replace("ft_", "")
        valores = g.get(campo) if campo in ("codiss", "reciss", "cfop", "tes", "esp") else None
        if valores is not None and not _passa(valores, f):
            alvo = f" {f.get('valor')}" if f.get("valor") not in (None, "") else ""
            motivos.append(f"filtro {campo} {f.get('operador')}{alvo} (nota: {'/'.join(sorted(valores)) or 'vazio'})")
    return "; ".join(motivos) or "filtros da regra"


def diagnosticar(dados: DadosImpostos) -> Diagnostico:
    diag = Diagnostico()
    coluna, oposta = dados.coluna, dados.oposta

    # ---------- Lado do razao: lancamentos do lado usado que nao casaram ----------
    nao_casados = [r for r in dados.razao if r["m"] is False and dados.valor_lado(r) > 0]
    soma_nao_casada_nf: dict[str, float] = {}
    for r in nao_casados:
        if r["nf"]:
            soma_nao_casada_nf[r["nf"]] = round(soma_nao_casada_nf.get(r["nf"], 0) + dados.valor_lado(r), 2)

    nfs_par_divergente: set[str] = set()
    for r in nao_casados:
        valor = dados.valor_lado(r)
        nf = r["nf"]
        if not nf:
            diag.adicionar("sem_nf", "razao", valor,
                           "Sem NF reconhecível na CT2_KEY nem no histórico.", lancamento=r["i"])
            continue

        estorno = next((o for o in dados.lancamentos_da_nf(nf)
                        if o["i"] != r["i"] and abs(dados.valor_oposto(o) - valor) <= TOLERANCIA), None)
        if estorno is not None:
            diag.adicionar("estorno_anulado", "razao", valor,
                           f"Lançamento a {coluna} e estorno a {oposta} com o mesmo valor para a mesma NF "
                           "(nota cancelada/excluída). Não há nota no SFT para casar; o par se anula no saldo.",
                           lancamento=r["i"])
            continue

        if not dados.periodo_sft.contem(r["dt"]):
            diag.adicionar("fora_periodo_sft", "razao", valor,
                           f"Data do lançamento fora do período do SFT ({dados.periodo_sft.texto()}).",
                           lancamento=r["i"])
            continue

        g = dados.sft.get(nf)
        if g is None:
            diag.adicionar("nf_ausente_sft", "razao", valor,
                           "A NF não está no SFT carregado: nota cancelada/excluída (o estorno pode estar em "
                           "outro LP ou período), filial/período/tipo de movimento fora da carga do SFT, ou NF "
                           "registrada com outro número.", lancamento=r["i"])
            continue
        if not g["na_regra"]:
            diag.adicionar("nf_fora_regra", "razao", valor,
                           f"A NF está no SFT mas a regra do imposto a excluiu: {_motivo_fora_regra(dados, g)}.",
                           lancamento=r["i"])
            continue
        if g["m"]:
            diag.adicionar("nf_ja_casada", "razao", valor,
                           "A NF já casou com outro lançamento; este é adicional (duplicidade ou complemento).",
                           lancamento=r["i"])
            continue
        nfs_par_divergente.add(nf)
        soma = soma_nao_casada_nf.get(nf, valor)
        if abs(soma - g["v"]) <= TOLERANCIA and soma != valor:
            diag.adicionar("nf_dividida", "razao", valor,
                           "Vários lançamentos da NF somam o valor do SFT; o casamento 1:1 não fechou.",
                           lancamento=r["i"])
        elif abs(valor - g["v"]) <= ARREDONDAMENTO:
            diag.adicionar("arredondamento", "razao", valor,
                           f"Diferença de até R$ {ARREDONDAMENTO:.2f} entre razão e SFT.", lancamento=r["i"])
        else:
            diag.adicionar("valor_divergente", "razao", valor,
                           "A NF está no SFT com outro valor de imposto (alíquota, base, item sem o imposto "
                           "ou nota complementar).", lancamento=r["i"])

    # ---------- Lado do SFT: notas da regra que nao casaram ----------
    for nf, g in dados.sft.items():
        if not g["na_regra"] or g["m"] or abs(g["v"]) < TOLERANCIA or nf in nfs_par_divergente:
            continue
        lancs = dados.lancamentos_da_nf(nf)
        if any(dados.valor_oposto(r) > 0 for r in lancs) and not any(dados.valor_lado(r) > 0 for r in lancs):
            diag.adicionar("sft_lado_oposto", "sft", g["v"],
                           f"A NF só tem lançamento a {oposta} nesta conta (a regra casa com {coluna}).", nota=nf)
        elif not dados.periodo_razao.contem(g["dt"]):
            diag.adicionar("sft_fora_periodo_razao", "sft", g["v"],
                           f"Data da nota fora do período do razão ({dados.periodo_razao.texto()}).", nota=nf)
        else:
            lote = (dados.cargas.get("razao") or {}).get("lote")
            dica = f" A carga do razão filtrou lote(s) {lote}; a nota pode estar em outro lote." if lote else ""
            diag.adicionar("sft_nao_contabilizada", "sft", g["v"],
                           "A NF não tem lançamento nesta conta: contabilização não gerada/pendente, LP sem "
                           "esta conta ou lançada em outra conta." + dica, nota=nf)

    # ---------- Globais ----------
    total_sft = abs(float(dados.resumo.get("total_sft") or 0))
    total_lado = abs(float(dados.resumo.get(f"total_{coluna}_razao") or 0))
    total_oposto = abs(float(dados.resumo.get(f"total_{oposta}_razao") or 0))
    if total_sft and abs(total_sft - total_oposto) <= max(1.0, total_sft * 0.01) and abs(total_sft - total_lado) > max(1.0, total_sft * 0.01):
        diag.adicionar("lado_invertido", "global", round(total_lado - total_sft, 2),
                       f"Total do SFT ({total_sft:,.2f}) bate com o {oposta} do razão ({total_oposto:,.2f}), "
                       f"mas a regra casa com {coluna} ({total_lado:,.2f}). Revise o lado no cadastro de regras.")
    if (dados.periodo_razao.ini or dados.periodo_sft.ini) and not dados.periodo_razao.igual(dados.periodo_sft):
        diag.adicionar("periodo_cargas_diferente", "global", 0.0,
                       f"Razão carregado de {dados.periodo_razao.texto()} e SFT de {dados.periodo_sft.texto()}. "
                       "Recarregue os dois com o mesmo período.")
    return diag


def resumo_causa(dados: DadosImpostos, c: Causa, amostra: int = 8) -> dict:
    nfs = c.nfs(dados)
    return {
        "causa": c.causa, "lado": c.lado, "qtd": len(c.lancamentos) or len(c.notas),
        "valor": c.valor, "nfs": nfs[:amostra], "mais_nfs": max(0, len(nfs) - amostra),
        "descricao": c.descricao,
    }


def periodo_texto(dados: DadosImpostos) -> dict:
    datas = [r["dt"] for r in dados.razao if r["dt"]]
    return {
        "carga_razao": dados.periodo_razao.texto(),
        "carga_sft": dados.periodo_sft.texto(),
        "lancamentos_de": fmt_data(min(datas)) if datas else "",
        "lancamentos_ate": fmt_data(max(datas)) if datas else "",
    }
