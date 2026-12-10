"""
Diagnostico deterministico de divergencias de conciliacao.

Reproduz, em codigo, a investigacao manual feita sobre um grupo/LP sem
matching: dado o que NAO casou de cada lado, aponta a causa mais provavel
(CFOP/TES/Especie fora da config, registro realmente ausente do outro lado,
ou divergencia pura de valor) -- sem depender de IA generativa para o
calculo. A camada de IA (services/ia_service.py) so' transforma esse
diagnostico estruturado em texto explicativo; o numero nunca vem do modelo.
"""
import re
from typing import Any

from schemas.analise import DiagnosticoDivergencia, MotivoDivergencia

# Mesmo padrao usado em tools/fiscal/match_ct2_sft.py para extrair o numero
# da NF/CT-e de historicos de razao como "DEVOLUCAO COMPRA NFE 2202566".
_NF_HISTORICO_RE = re.compile(r"(?:NFE?|CTE)\.?\s*(\d+)", re.IGNORECASE)

_CHAVES_VALOR = ("valor", "valcont", "debito", "credito", "entrada", "saida")


def _valor_registro(registro: dict[str, Any]) -> float:
    for chave in _CHAVES_VALOR:
        if chave in registro and registro[chave] not in (None, ""):
            try:
                return float(registro[chave])
            except (TypeError, ValueError):
                continue
    return 0.0


def _nf_normalizada(valor: Any) -> str:
    return re.sub(r"^0+(?=\d)", "", str(valor or "").strip())


def _extrair_nf_historico(historico: str) -> str | None:
    m = _NF_HISTORICO_RE.search(historico or "")
    return _nf_normalizada(m.group(1)) if m else None


def _diagnostico_fiscal(
    registros_a: list[dict],
    candidatos_brutos_b: list[dict],
    config: dict[str, Any],
    registros_b_so: list[dict] | None = None,
) -> list[MotivoDivergencia]:
    """
    registros_a         = registros CT2 que nao casaram (lado A = razao contabil)
    candidatos_brutos_b = registros SFT sem filtro CFOP/TES (para lookup de NF)
    registros_b_so      = registros SFT que nao casaram (lado B = livro fiscal)
    """
    cfops_inc = {str(c).strip() for c in (config.get("cfops") or [])}
    cfops_exc = {str(c).strip() for c in (config.get("cfops_excluir") or [])}
    tes_inc = {str(t).strip() for t in (config.get("tes_codes") or [])}
    tes_exc = {str(t).strip() for t in (config.get("tes_codes_excluir") or [])}
    especies_inc = {str(e).strip() for e in (config.get("especies") or [])}
    especies_exc = {str(e).strip() for e in (config.get("especies_excluir") or [])}

    candidatos_por_nf: dict[str, list[dict]] = {}
    for c in candidatos_brutos_b:
        nf = _nf_normalizada(c.get("nf"))
        if nf:
            candidatos_por_nf.setdefault(nf, []).append(c)

    # grupos acumulam casos que NAO sao por-nota (cfop/tes/especie/valor_divergente)
    grupos: dict[str, dict] = {}

    def _registrar_grupo(causa: str, descricao: str, registro: dict, valor: float):
        g = grupos.setdefault(causa, {"descricao": descricao, "registros": [], "valor": 0.0, "nfs": []})
        g["registros"].append(registro)
        g["valor"] = round(g["valor"] + valor, 2)
        nf_lbl = _extrair_nf_historico(registro.get("historico", ""))
        if nf_lbl and nf_lbl not in g["nfs"]:
            g["nfs"].append(nf_lbl)

    motivos_por_nota: list[MotivoDivergencia] = []

    for reg in registros_a:
        nf = _extrair_nf_historico(reg.get("historico", ""))
        valor = _valor_registro(reg)
        candidatos = candidatos_por_nf.get(nf, []) if nf else []
        nf_txt = f"NF {nf}" if nf else "NF nao identificada"

        if not candidatos:
            # Cada nota CT2 sem par SFT vira motivo individual (lado A = CT2)
            motivos_por_nota.append(MotivoDivergencia(
                causa="so_ct2",
                descricao=(
                    f"{nf_txt}: lancamento presente no CT2 mas sem nota correspondente no SFT. "
                    "Pode estar fora do periodo/filtro do SFT, ou a nota nao foi registrada "
                    "no livro fiscal."
                ),
                registros_afetados=[reg],
                valor_total_impactado=round(valor, 2),
            ))
            continue

        candidato = candidatos[0]
        cfop = str(candidato.get("cfop") or "").strip()
        tes = str(candidato.get("tes") or "").strip()
        especie = str(candidato.get("especie") or "").strip()

        cfop_fora = bool(cfops_inc) and not any(c in cfop for c in cfops_inc)
        cfop_excluido = bool(cfops_exc) and any(c in cfop for c in cfops_exc)
        tes_fora = bool(tes_inc) and not any(t in tes for t in tes_inc)
        tes_excluido = bool(tes_exc) and any(t in tes for t in tes_exc)
        especie_fora = bool(especies_inc) and not any(e in especie for e in especies_inc)
        especie_excluida = bool(especies_exc) and any(e in especie for e in especies_exc)

        if cfop_fora or cfop_excluido:
            _registrar_grupo(
                "cfop_nao_configurado",
                f"CFOP {cfop} nao esta na lista de CFOPs configurada para este LP "
                "(ou esta na lista de exclusao).",
                reg, valor,
            )
        elif tes_fora or tes_excluido:
            _registrar_grupo(
                "tes_nao_configurado",
                f"TES {tes} nao esta na lista de TES configurada para este LP "
                "(ou esta na lista de exclusao).",
                reg, valor,
            )
        elif especie_fora or especie_excluida:
            _registrar_grupo(
                "especie_nao_configurada",
                f"Especie {especie} nao esta na lista configurada para este LP "
                "(ou esta na lista de exclusao).",
                reg, valor,
            )
        else:
            valor_candidato = _valor_registro(candidato)
            motivos_por_nota.append(MotivoDivergencia(
                causa="valor_divergente",
                descricao=(
                    f"{nf_txt}: existe no CT2 e passa nos filtros, mas o valor nao bate "
                    f"(CT2={valor:.2f}, SFT={valor_candidato:.2f})."
                ),
                registros_afetados=[reg],
                valor_total_impactado=round(valor, 2),
            ))

    # Loop B: registros SFT sem par CT2 — cada nota vira motivo individual (lado B = SFT)
    for reg in (registros_b_so or []):
        nf = _nf_normalizada(reg.get("nf") or "")
        nf_txt = f"NF {nf}" if nf else "NF nao identificada"
        filial = reg.get("filial") or ""
        cliefor = reg.get("cliefor") or ""
        detalhe = ""
        if filial:
            detalhe += f" filial={filial}"
        if cliefor:
            detalhe += f" cli/for={cliefor}"
        valor = _valor_registro(reg)
        motivos_por_nota.append(MotivoDivergencia(
            causa="so_sft",
            descricao=(
                f"{nf_txt}{detalhe}: presente no SFT mas sem lancamento correspondente no CT2. "
                "A nota pode estar ausente da carga CT2 (periodo, lote, conta) ou ainda "
                "nao foi contabilizada."
            ),
            registros_afetados=[reg],
            valor_total_impactado=round(valor, 2),
        ))

    # Converte grupos acumulados (cfop/tes/especie) em motivos com lista de NFs
    motivos_grupo: list[MotivoDivergencia] = []
    for causa, g in grupos.items():
        nfs_str = ", ".join(f"NF {n}" for n in g["nfs"]) if g["nfs"] else "NF nao identificada"
        descricao = g["descricao"] + f" Nota(s) afetada(s): {nfs_str}."
        motivos_grupo.append(MotivoDivergencia(
            causa=causa, descricao=descricao,
            registros_afetados=g["registros"], valor_total_impactado=g["valor"],
        ))

    return motivos_grupo + motivos_por_nota


_DESCRICOES_FINANCEIRO = {
    "SO_FINANCEIRO": "Existe titulo no Financeiro para este codigo, mas nenhum lancamento "
                      "correspondente foi encontrado no Razao Contabil.",
    "SO_CONTABILIDADE": "existe lançamentos no razão contábil para este código, mas nenhum "
                         "título correspondente foi encontrado no financeiro.",
    "DIVERGENTE_VALOR": "O codigo tem lancamentos nos dois lados, mas a soma dos valores nao coincide.",
}


def _valor_titulos(titulos: list[dict]) -> float:
    return round(sum(abs(float(t.get("valor") or 0)) for t in titulos), 2)


def _valor_lancamentos(lancamentos: list[dict]) -> float:
    return round(sum(abs(float(l.get("valor") or 0)) for l in lancamentos), 2)


def _documentos(registros: list[dict], *campos: str) -> list[str]:
    """Lista deduplicada (preserva ordem) de documentos/identificadores de uma lista de registros."""
    vistos: set[str] = set()
    docs: list[str] = []
    for r in registros:
        for campo in campos:
            valor = str(r.get(campo) or "").strip()
            if valor:
                if valor not in vistos:
                    vistos.add(valor)
                    docs.append(valor)
                break
    return docs


def _referencia_titulos(registros: list[dict], *campos: str) -> str:
    docs = _documentos(registros, *campos)
    if docs:
        return ", ".join(docs)
    return f"{len(registros)} título(s) sem número identificado"


def _ref_financeiro_fallback(reg: dict) -> str:
    """
    Referencia de documento para os casos financeiros SEM enriquecimento CT2
    (SO_FINANCEIRO/SO_CONTABILIDADE/DIVERGENTE_VALOR "puros"). Tenta o numero
    do titulo/lancamento nas listas de detalhe; se nao houver, cai no codigo
    do cliente/fornecedor (sempre presente) em vez de deixar a causa sem
    nenhuma referencia.
    """
    titulos = reg.get("lancamentos_financeiro_detalhes") or reg.get("registros_match_financeiro") or []
    lancamentos = reg.get("lancamentos_razao_detalhes") or []
    docs = _documentos(titulos, "documento") or _documentos(lancamentos, "documento")
    if docs:
        return f" Documento(s): {', '.join(docs)}."
    codigo = str(reg.get("codigo") or "").strip()
    return f" Codigo: {codigo}." if codigo else ""


def _diagnostico_financeiro(registros_a: list[dict]) -> list[MotivoDivergencia]:
    motivos = []
    for reg in registros_a:
        causa = reg.get("tipo_diferenca") or "DIVERGENTE_VALOR"
        valor = abs(float(reg.get("diferenca") or 0))

        # Titulos cuja chave CT2 foi buscada pelo conciliacao-api (ver
        # ct2_lancamento_service.py). Tres desfechos possiveis:
        # - achou em outra conta: foi contabilizado, so' nao na conta analisada
        # - nao achou nada: o titulo realmente nao foi contabilizado em lugar nenhum
        # - sem info (ct2_lancamento ausente): chave CT2 indisponivel (upload
        #   manual de Excel, ou titulo fora da janela de busca) -- cai no
        #   motivo generico de SO_FINANCEIRO, sem confirmar nem descartar.
        # SO_FINANCEIRO popula lancamentos_financeiro_detalhes; DIVERGENTE_VALOR
        # (e os demais tipos) populam registros_match_financeiro -- mesmo
        # fallback usado no conciliacao-api/frontend pra montar a grid.
        titulos = reg.get("lancamentos_financeiro_detalhes") or reg.get("registros_match_financeiro") or []
        titulos_outra_conta = []
        titulos_nao_contabilizados = []
        for t in titulos:
            ct2 = t.get("ct2_lancamento")
            if ct2 is None:
                continue
            if ct2.get("refletiu_em_outra_conta"):
                titulos_outra_conta.append(t)
            elif not ct2.get("encontrado"):
                titulos_nao_contabilizados.append(t)

        if causa in ("SO_FINANCEIRO", "DIVERGENTE_VALOR") and (titulos_outra_conta or titulos_nao_contabilizados):
            if titulos_outra_conta:
                contas = sorted({
                    c
                    for t in titulos_outra_conta
                    for c in (t.get("ct2_lancamento") or {}).get("contas_diferentes", [])
                })
                refs = _referencia_titulos(titulos_outra_conta, "documento")
                motivos.append(MotivoDivergencia(
                    causa="LANCADO_OUTRA_CONTA_CONTABIL",
                    descricao=(
                        f"O(s) título(s) {refs} existe(m) no Financeiro, mas a razão contábil "
                        f"mostra que foi(ram) contabilizado(s) em outra conta ({', '.join(contas)}), "
                        "não na conta analisada."
                    ),
                    registros_afetados=titulos_outra_conta,
                    valor_total_impactado=_valor_titulos(titulos_outra_conta),
                ))

            if titulos_nao_contabilizados:
                refs = _referencia_titulos(titulos_nao_contabilizados, "documento")
                motivos.append(MotivoDivergencia(
                    causa="NAO_CONTABILIZADO",
                    descricao=(
                        f"Busca na razão contábil não encontrou nenhum lançamento (em nenhuma "
                        f"conta) para o(s) título(s) {refs} -- existe(m) no Financeiro mas "
                        "ainda não foi(ram) contabilizado(s)."
                    ),
                    registros_afetados=titulos_nao_contabilizados,
                    valor_total_impactado=_valor_titulos(titulos_nao_contabilizados),
                ))

            valor_explicado = round(
                _valor_titulos(titulos_outra_conta) + _valor_titulos(titulos_nao_contabilizados), 2
            )
            valor_restante = round(valor - valor_explicado, 2)
            if valor_restante > 0.01:
                motivos.append(MotivoDivergencia(
                    causa=causa,
                    descricao=_DESCRICOES_FINANCEIRO.get(causa, "Divergencia nao classificada.") + _ref_financeiro_fallback(reg),
                    registros_afetados=[reg],
                    valor_total_impactado=valor_restante,
                ))
            continue

        # SO_CONTABILIDADE: processo inverso do SO_FINANCEIRO -- pra cada
        # lancamento da razao sem titulo casado pelo matching normal, o
        # conciliacao-api ja decodificou o ct2_key e procurou o titulo no
        # financeiro (ver analise_diferencas_service.py::
        # _buscar_titulo_financeiro_por_ct2_key). Dois desfechos uteis:
        # - sem ct2_key: lancamento manual, nunca teve titulo
        # - com ct2_key e titulo encontrado: titulo existe, so' nao casou pelo
        #   criterio de data/valor
        if causa == "SO_CONTABILIDADE":
            lancamentos = reg.get("lancamentos_razao_detalhes") or []
            lancamentos_manuais = [l for l in lancamentos if l.get("lancamento_manual")]
            lancamentos_titulo_existe = [
                l for l in lancamentos
                if not l.get("lancamento_manual") and (l.get("titulo_financeiro") or {}).get("titulo_encontrado")
            ]

            if lancamentos_manuais or lancamentos_titulo_existe:
                if lancamentos_manuais:
                    refs_manuais = _referencia_titulos(lancamentos_manuais, "documento")
                    motivos.append(MotivoDivergencia(
                        causa="LANCAMENTO_MANUAL",
                        descricao=(
                            f"Lançamento(s) {refs_manuais}: não tem(êm) chave de origem (CT2_KEY) -- "
                            "foi(ram) lançamento(s) manual/direto, não gerado(s) a partir de um título do "
                            "Financeiro, então não há título correspondente a procurar."
                        ),
                        registros_afetados=lancamentos_manuais,
                        valor_total_impactado=_valor_lancamentos(lancamentos_manuais),
                    ))

                if lancamentos_titulo_existe:
                    refs_existe = _referencia_titulos(lancamentos_titulo_existe, "documento")
                    motivos.append(MotivoDivergencia(
                        causa="TITULO_EXISTE_FORA_DO_MATCH",
                        descricao=(
                            f"Lançamento(s) {refs_existe}: o título financeiro que o(s) originou "
                            "realmente existe no Financeiro -- só não foi casado pelo critério "
                            "automático de data/valor (provável diferença entre data de emissão e "
                            "data de contabilização, ou tolerância de valor)."
                        ),
                        registros_afetados=lancamentos_titulo_existe,
                        valor_total_impactado=_valor_lancamentos(lancamentos_titulo_existe),
                    ))

                valor_explicado = round(
                    _valor_lancamentos(lancamentos_manuais) + _valor_lancamentos(lancamentos_titulo_existe), 2
                )
                valor_restante = round(valor - valor_explicado, 2)
                if valor_restante > 0.01:
                    motivos.append(MotivoDivergencia(
                        causa=causa,
                        descricao=_DESCRICOES_FINANCEIRO.get(causa, "Divergencia nao classificada.") + _ref_financeiro_fallback(reg),
                        registros_afetados=[reg],
                        valor_total_impactado=valor_restante,
                    ))
                continue

        motivos.append(MotivoDivergencia(
            causa=causa,
            descricao=_DESCRICOES_FINANCEIRO.get(causa, "Divergencia nao classificada.") + _ref_financeiro_fallback(reg),
            registros_afetados=[reg],
            valor_total_impactado=round(valor, 2),
        ))
    return motivos


def _doc_key(registro: dict[str, Any]) -> str:
    """Mesma normalizacao de tools/banco/calc_diferencas_banco.py::_normalizar_numero_documento."""
    valor = registro.get("numero") or registro.get("documento_extraido") or registro.get("chave_documento") or ""
    digitos = "".join(re.findall(r"\d+", str(valor)))
    return digitos.lstrip("0") or "0"


def _diagnostico_bancario(registros_a: list[dict], registros_b: list[dict]) -> list[MotivoDivergencia]:
    por_doc_b: dict[str, list[dict]] = {}
    for r in registros_b:
        por_doc_b.setdefault(_doc_key(r), []).append(r)

    # Um motivo por lancamento (nao agrupado por causa) para que o numero do
    # documento apareca sempre na descricao -- mesmo nivel de detalhe que o
    # diagnostico fiscal ja usa por NF (ver _diagnostico_fiscal).
    motivos: list[MotivoDivergencia] = []
    for reg in registros_a:
        valor = _valor_registro(reg)
        chave = _doc_key(reg)
        candidatos = por_doc_b.get(chave, []) if chave != "0" else []
        docs = _documentos([reg], "numero", "documento_extraido", "chave_documento")
        doc_txt = f"Documento {docs[0]}" if docs else "Lancamento sem numero de documento identificado"

        if not candidatos:
            motivos.append(MotivoDivergencia(
                causa="documento_ausente",
                descricao=(
                    f"{doc_txt}: nao ha lancamento com o mesmo numero de documento do outro "
                    "lado dentro do periodo analisado."
                ),
                registros_afetados=[reg],
                valor_total_impactado=round(valor, 2),
            ))
        else:
            valor_candidato = _valor_registro(candidatos[0])
            motivos.append(MotivoDivergencia(
                causa="valor_divergente",
                descricao=(
                    f"{doc_txt}: existe lancamento com o mesmo numero de documento do outro "
                    f"lado, mas o valor diverge (lado A={valor:.2f}, lado B={valor_candidato:.2f})."
                ),
                registros_afetados=[reg],
                valor_total_impactado=round(valor, 2),
            ))

    return motivos


def _diagnostico_estoque(registros_a: list[dict], registros_b: list[dict]) -> list[MotivoDivergencia]:
    grupos: dict[str, dict] = {}

    def _registrar(causa: str, descricao: str, registro: dict, valor: float):
        g = grupos.setdefault(causa, {"descricao": descricao, "registros": [], "valor": 0.0})
        g["registros"].append(registro)
        g["valor"] = round(g["valor"] + valor, 2)

    for reg in registros_a:
        data = str(reg.get("data") or "")
        cf = str(reg.get("cf") or "")
        valor = _valor_registro(reg)

        mesmo_cf = [r for r in registros_b if str(r.get("cf") or "") == cf]
        mesma_data = [r for r in registros_b if str(r.get("data") or "") == data]

        if mesmo_cf and not mesma_data:
            outra_data = mesmo_cf[0].get("data")
            _registrar(
                "data_divergente",
                f"Existe registro do outro lado com o mesmo CF/movimento ({cf}), mas em data "
                f"diferente ({data} vs {outra_data}).",
                reg, valor,
            )
        elif mesma_data and not mesmo_cf:
            outro_cf = mesma_data[0].get("cf")
            _registrar(
                "cf_divergente",
                f"Existe registro do outro lado na mesma data ({data}), mas com CF/movimento "
                f"diferente ({cf} vs {outro_cf}).",
                reg, valor,
            )
        else:
            _registrar(
                "registro_ausente",
                "Nao ha registro do outro lado com a mesma data nem o mesmo CF/movimento -- "
                "lancamento provavelmente ausente de um dos lados.",
                reg, valor,
            )

    return [
        MotivoDivergencia(causa=c, descricao=g["descricao"], registros_afetados=g["registros"], valor_total_impactado=g["valor"])
        for c, g in grupos.items()
    ]


def _extrair_nf_ct2_key(ct2_key: Any) -> str | None:
    """Mesmo layout usado em tools/fiscal/match_ct2_sft.py::_extrair_chave_ct2: NF nas posicoes 4:13."""
    chave = str(ct2_key or "").strip()
    if len(chave) < 13:
        return None
    return _nf_normalizada(chave[4:13])


def _diagnostico_impostos(
    registros_a: list[dict], registros_b: list[dict], contexto: dict[str, Any],
) -> list[MotivoDivergencia]:
    campo_imposto = contexto.get("campo_imposto")

    def _valor_sft(registro: dict) -> float:
        if campo_imposto and registro.get(campo_imposto) not in (None, ""):
            try:
                return float(registro[campo_imposto])
            except (TypeError, ValueError):
                pass
        for k, v in registro.items():
            if k not in ("filial", "nf", "cliefor", "qtd_itens") and isinstance(v, (int, float)):
                return float(v)
        return 0.0

    por_nf_b: dict[str, list[dict]] = {}
    for r in registros_b:
        nf = _nf_normalizada(r.get("nf"))
        if nf:
            por_nf_b.setdefault(nf, []).append(r)

    grupos: dict[str, dict] = {}

    def _registrar(causa: str, descricao: str, registro: dict, valor: float):
        g = grupos.setdefault(causa, {"descricao": descricao, "registros": [], "valor": 0.0})
        g["registros"].append(registro)
        g["valor"] = round(g["valor"] + valor, 2)

    for reg in registros_a:
        valor = _valor_registro(reg)
        nf = _extrair_nf_ct2_key(reg.get("ct2_key")) or _extrair_nf_historico(reg.get("historico", ""))

        if not nf:
            _registrar(
                "sem_referencia_nf",
                "Não foi possível identificar o número da NF deste lançamento (sem chave da "
                "razão contábil válida e sem NF reconhecida no histórico) -- revisão manual necessária.",
                reg, valor,
            )
            continue

        candidatos = por_nf_b.get(nf, [])
        if not candidatos:
            _registrar(
                "registro_ausente",
                f"Nao ha nota {nf} no SFT (pode ter sido filtrada por tipo de movimento ou "
                "exportacao na tela, ou realmente nao existe la).",
                reg, valor,
            )
        else:
            valor_sft = _valor_sft(candidatos[0])
            _registrar(
                "valor_divergente",
                f"Existe a nota {nf} no SFT, mas o valor do imposto nao bate (razao="
                f"{valor:.2f}, sft={valor_sft:.2f}) -- possivel CFOP/aliquota que nao gera "
                "esse imposto, ou NF dividida em itens que nao reconciliou na soma.",
                reg, valor,
            )

    return [
        MotivoDivergencia(causa=c, descricao=g["descricao"], registros_afetados=g["registros"], valor_total_impactado=g["valor"])
        for c, g in grupos.items()
    ]


def _diagnostico_generico(
    registros_a: list[dict], registros_b: list[dict], rotulo_a: str, rotulo_b: str,
) -> list[MotivoDivergencia]:
    motivos = []
    if registros_a:
        motivos.append(MotivoDivergencia(
            causa="nao_conciliado_lado_a",
            descricao=f"Registros de \"{rotulo_a}\" sem correspondencia no outro lado.",
            registros_afetados=registros_a,
            valor_total_impactado=round(sum(_valor_registro(r) for r in registros_a), 2),
        ))
    if registros_b:
        motivos.append(MotivoDivergencia(
            causa="nao_conciliado_lado_b",
            descricao=f"Registros de \"{rotulo_b}\" sem correspondencia no outro lado.",
            registros_afetados=registros_b,
            valor_total_impactado=round(sum(_valor_registro(r) for r in registros_b), 2),
        ))
    return motivos


def diagnosticar(
    dominio: str,
    registros_nao_conciliados_a: list[dict],
    registros_nao_conciliados_b: list[dict],
    rotulo_a: str,
    rotulo_b: str,
    config: dict[str, Any],
    candidatos_brutos_b: list[dict],
    contexto: dict[str, Any] | None = None,
) -> DiagnosticoDivergencia:
    contexto = contexto or {}
    if dominio == "fiscal" and (candidatos_brutos_b or registros_nao_conciliados_b):
        motivos = _diagnostico_fiscal(
            registros_nao_conciliados_a, candidatos_brutos_b or [], config,
            registros_b_so=registros_nao_conciliados_b,
        )
    elif dominio == "financeiro":
        motivos = _diagnostico_financeiro(registros_nao_conciliados_a)
    elif dominio == "bancario":
        motivos = _diagnostico_bancario(registros_nao_conciliados_a, registros_nao_conciliados_b)
    elif dominio == "estoque":
        motivos = _diagnostico_estoque(registros_nao_conciliados_a, registros_nao_conciliados_b)
    elif dominio == "impostos":
        motivos = _diagnostico_impostos(registros_nao_conciliados_a, registros_nao_conciliados_b, contexto)
    else:
        motivos = _diagnostico_generico(
            registros_nao_conciliados_a, registros_nao_conciliados_b, rotulo_a, rotulo_b,
        )

    return DiagnosticoDivergencia(
        motivos=motivos,
        valor_total_nao_conciliado_a=round(sum(_valor_registro(r) for r in registros_nao_conciliados_a), 2),
        valor_total_nao_conciliado_b=round(sum(_valor_registro(r) for r in registros_nao_conciliados_b), 2),
    )
