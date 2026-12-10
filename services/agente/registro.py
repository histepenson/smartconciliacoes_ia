"""
Registro de ferramentas que o agente de IA pode chamar, por dominio.

Cada dominio (impostos, e no futuro fiscal/financeiro/...) registra aqui as
suas ferramentas. O loop do agente (services/agente/loop.py) le o registro do
dominio e expoe as ferramentas ao modelo; o prompt do dominio monta o "mapa"
(qual ferramenta usar para cada causa) a partir do campo `quando_usar`.

Regras para quem cria ferramenta nova:
- a resposta deve ser compacta (chaves curtas, valores arredondados, listas
  limitadas) -- cada byte devolvido vira token de entrada nas proximas voltas;
- o calculo e' sempre feito aqui em Python; o modelo so' decide o que consultar
  e redige a conclusao.
"""
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Ferramenta:
    nome: str
    descricao: str
    quando_usar: str
    parametros: dict[str, Any]          # propriedades do JSON Schema
    obrigatorios: tuple[str, ...]
    executar: Callable[[Any, dict], Any]  # (contexto_do_dominio, entrada) -> dict/list serializavel

    def definicao(self) -> dict:
        return {
            "name": self.nome,
            "description": f"{self.descricao} Quando usar: {self.quando_usar}",
            "input_schema": {
                "type": "object",
                "properties": self.parametros,
                "required": list(self.obrigatorios),
                "additionalProperties": False,
            },
            "strict": True,
        }


_REGISTRO: dict[str, list[Ferramenta]] = {}


def registrar(dominio: str, ferramenta: Ferramenta) -> Ferramenta:
    lista = _REGISTRO.setdefault(dominio, [])
    if any(f.nome == ferramenta.nome for f in lista):
        raise ValueError(f"Ferramenta '{ferramenta.nome}' ja registrada no dominio '{dominio}'")
    lista.append(ferramenta)
    return ferramenta


def ferramentas(dominio: str) -> list[Ferramenta]:
    return list(_REGISTRO.get(dominio, []))


def mapa_texto(dominio: str) -> str:
    """Tabela 'ferramenta -> quando usar' para o prompt do dominio."""
    return "\n".join(f"- {f.nome}: {f.quando_usar}" for f in ferramentas(dominio))
