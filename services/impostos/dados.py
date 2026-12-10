"""
Dados da conciliacao de impostos ja normalizados para o diagnostico e para as
ferramentas do agente. Monta, a partir do payload do conciliacao-api:

- razao: todos os lancamentos da conta (debito E credito), com a NF
  identificada e a marca de casado (m) para os do lado usado no matching;
- sft: as notas do SFT agregadas por NF (antes da regra do imposto), com o
  valor que a regra considera, se a nota entrou na regra e se casou.

Formatos compactos de proposito: sao a materia-prima das respostas das
ferramentas, que viram tokens para o modelo.
"""
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

_RE_NF_HIST = re.compile(r"N\.?\s*F(?:ISCAL|S?E)?\W{0,3}0*(\d{1,9})", re.I)
_RE_NUM = re.compile(r"\d{4,9}")
_RE_LP_ORIGEM = re.compile(r"-LP(\d{3})-(\d{3})")


def norm_nf(valor: Any) -> str:
    digitos = re.sub(r"\D", "", str(valor or ""))
    return digitos.lstrip("0") or ("0" if digitos else "")


def num(valor: Any) -> float:
    try:
        return round(float(valor or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def data(valor: Any) -> datetime | None:
    texto = str(valor or "").strip()
    for formato in ("%d/%m/%Y", "%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto[:10], formato)
        except ValueError:
            continue
    return None


def fmt_data(d: datetime | None) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


@dataclass
class Periodo:
    ini: datetime | None = None
    fim: datetime | None = None

    def contem(self, d: datetime | None) -> bool:
        if d is None or (self.ini is None and self.fim is None):
            return True
        return (self.ini is None or d >= self.ini) and (self.fim is None or d <= self.fim)

    def texto(self) -> str:
        return f"{fmt_data(self.ini)} a {fmt_data(self.fim)}" if (self.ini or self.fim) else "?"

    def igual(self, outro: "Periodo") -> bool:
        return self.ini == outro.ini and self.fim == outro.fim


@dataclass
class DadosImpostos:
    contexto: dict
    regra: dict
    resumo: dict
    cargas: dict
    coluna: str                      # "debito" ou "credito" (lado usado no matching)
    razao: list[dict] = field(default_factory=list)
    sft: dict[str, dict] = field(default_factory=dict)
    periodo_razao: Periodo = field(default_factory=Periodo)
    periodo_sft: Periodo = field(default_factory=Periodo)

    @property
    def oposta(self) -> str:
        return "credito" if self.coluna == "debito" else "debito"

    def valor_lado(self, lanc: dict) -> float:
        return lanc["d"] if self.coluna == "debito" else lanc["c"]

    def valor_oposto(self, lanc: dict) -> float:
        return lanc["c"] if self.coluna == "debito" else lanc["d"]

    def lancamentos_da_nf(self, nf: str) -> list[dict]:
        return [r for r in self.razao if r["nf"] == nf]


def _periodo_carga(params: dict) -> Periodo:
    return Periodo(data((params or {}).get("data_ini")), data((params or {}).get("data_fim")))


def _lp(reg: dict) -> str:
    lp = str(reg.get("ct2_lp") or "").strip()
    seq = str(reg.get("ct2_sequen") or "").strip()
    if not lp:
        m = _RE_LP_ORIGEM.search(str(reg.get("ct2_origem") or ""))
        if m:
            lp, seq = m.group(1), m.group(2)
    return f"{lp}-{seq}" if lp and seq else lp


def _nf_do_lancamento(reg: dict, nfs_sft: set[str]) -> str:
    """NF do lancamento: tenta a CT2_KEY (filial de tamanho variavel) e o
    historico; prefere o candidato que existe no SFT."""
    chave = str(reg.get("ct2_key") or "")
    filial = str(reg.get("filial") or "").strip()
    historico = str(reg.get("historico") or "")

    candidatos: list[str] = []
    for inicio in {len(filial), 4, 6, 2} - {0}:
        if len(chave) >= inicio + 9:
            candidatos.append(norm_nf(chave[inicio:inicio + 9]))
    do_historico = [norm_nf(m.group(1)) for m in _RE_NF_HIST.finditer(historico)]
    numeros = [norm_nf(n) for n in _RE_NUM.findall(historico)]

    for c in do_historico + candidatos + numeros:
        if c and c != "0" and c in nfs_sft:
            return c
    if do_historico:
        return do_historico[0]
    if filial and len(chave) >= len(filial) + 9:
        return norm_nf(chave[len(filial):len(filial) + 9])
    return ""


def montar(payload: dict) -> DadosImpostos:
    regra = payload.get("regra") or {}
    resumo = payload.get("resumo") or {}
    coluna = resumo.get("coluna_razao") or "debito"
    campo = regra.get("codigo") or resumo.get("campo_imposto") or ""
    coluna_sft = regra.get("coluna_valor") or campo
    extra_saida = regra.get("coluna_extra_saida")

    dados = DadosImpostos(
        contexto=payload.get("contexto") or {},
        regra=regra,
        resumo=resumo,
        cargas=payload.get("cargas") or {},
        coluna=coluna,
    )
    dados.periodo_razao = _periodo_carga(dados.cargas.get("razao"))
    dados.periodo_sft = _periodo_carga(dados.cargas.get("sft"))

    # --- SFT por NF (antes da regra) ---
    regra_por_nf = {norm_nf(k): v for k, v in (payload.get("sft_na_regra") or {}).items()}
    for linha in payload.get("sft") or []:
        nf = norm_nf(linha.get("nf"))
        if not nf:
            continue
        g = dados.sft.setdefault(nf, {
            "nf": nf, "fil": set(), "cf": set(), "tm": set(), "cfop": set(), "tes": set(),
            "esp": set(), "est": set(), "codiss": set(), "reciss": set(),
            "dt": None, "itens": 0, "vc": 0.0, "bruto": 0.0,
        })
        for chave, origem in (("fil", "filial"), ("cf", "cliefor"), ("tm", "tipomov"), ("cfop", "cfop"),
                              ("tes", "tes"), ("esp", "especie"), ("est", "estado"),
                              ("codiss", "codiss"), ("reciss", "reciss")):
            valor = str(linha.get(origem) or "").strip()
            if valor:
                g[chave].add(valor)
        dt = data(linha.get("entrada") or linha.get("emissao"))
        if dt and (g["dt"] is None or dt < g["dt"]):
            g["dt"] = dt
        g["itens"] += 1
        g["vc"] = round(g["vc"] + num(linha.get("valcont")), 2)
        bruto = num(linha.get(coluna_sft))
        if extra_saida and str(linha.get("tipomov") or "").upper().startswith("S"):
            bruto += num(linha.get(extra_saida))
        g["bruto"] = round(g["bruto"] + bruto, 2)

    for nf, g in dados.sft.items():
        info = regra_por_nf.get(nf)
        g["na_regra"] = info is not None
        g["v"] = num(info.get("valor")) if info else 0.0
        g["m"] = bool(info.get("casado")) if info else False

    # --- Razao da conta ---
    nfs_sft = set(dados.sft)
    for i, reg in enumerate(payload.get("razao") or []):
        dados.razao.append({
            "i": i,
            "dt": data(reg.get("data")),
            "lote": str(reg.get("lote_sub_doc_linha") or reg.get("lote") or "")[:6],
            "lp": _lp(reg),
            "lp_desc": str(reg.get("ct5_desc") or "")[:40],
            "nf": _nf_do_lancamento(reg, nfs_sft),
            "d": num(reg.get("debito")),
            "c": num(reg.get("credito")),
            "h": str(reg.get("historico") or "")[:60],
            # casado so' existe para o lado usado no matching
            "m": reg.get("matched"),
        })
    return dados


def lanc_compacto(dados: DadosImpostos, r: dict) -> dict:
    saida = {"nf": r["nf"], "dt": fmt_data(r["dt"]), "lote": r["lote"], "lp": r["lp"], "h": r["h"]}
    if r["d"]:
        saida["d"] = r["d"]
    if r["c"]:
        saida["c"] = r["c"]
    if r["m"] is not None:
        saida["casado"] = bool(r["m"])
    return saida


def nota_compacta(g: dict) -> dict:
    saida = {
        "nf": g["nf"], "dt": fmt_data(g["dt"]), "tm": "/".join(sorted(g["tm"])),
        "cfop": sorted(g["cfop"])[:5], "tes": sorted(g["tes"])[:5], "esp": "/".join(sorted(g["esp"])),
        "fil": sorted(g["fil"])[:3], "cliefor": sorted(g["cf"])[:3], "itens": g["itens"],
        "valcont": g["vc"], "imposto_bruto": g["bruto"], "na_regra": g["na_regra"],
    }
    if g["na_regra"]:
        saida["valor_regra"] = g["v"]
        saida["casado"] = g["m"]
    if g["codiss"] or g["reciss"]:
        saida["codiss"] = sorted(g["codiss"])[:3]
        saida["reciss"] = sorted(g["reciss"])[:3]
    if g["est"] == {"EX"}:
        saida["exportacao"] = True
    return saida
