from typing import Any

from pydantic import BaseModel


class AnalisarImpostosRequest(BaseModel):
    """Payload montado pelo conciliacao-api (routers/analise_ia_router.py)."""
    empresa_id: int | None = None
    contexto: dict[str, Any] = {}          # conta_contabil, data_base
    regra: dict[str, Any] = {}             # cadastro concilia.imposto_regra
    resumo: dict[str, Any] = {}            # resumo da conciliacao
    cargas: dict[str, Any] = {}            # {"razao": parametros_json, "sft": parametros_json}
    razao: list[dict[str, Any]] = []       # lancamentos da conta (debito e credito), com matched no lado usado
    sft: list[dict[str, Any]] = []         # SFT bruto (antes da regra)
    sft_na_regra: dict[str, dict[str, Any]] = {}  # nf -> {valor, casado}
    usar_ia: bool = True
