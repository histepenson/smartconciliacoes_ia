# Conferência de Leasing (BBC) — Base de Conhecimento

## 1. O que é

Confere as movimentações de leasing da BBC (relatórios diários em Excel — Cancelamento, Contratos 2 e 6,
Contratos 4 —, prints via OCR e extrato Bradesco) contra o razão contábil importado. Somente leitura:
a conferência calcula em memória, não grava nada.

## 2. Regra de casamento (3 níveis)

1. **Macro**: total de débitos e créditos da base × razão.
2. **Por natureza**: soma da base por natureza × uma ou mais linhas do razão agrupadas por histórico
   (combinações de até 3 linhas).
3. **Combinação de naturezas**: naturezas que sobraram divergentes, somadas (mesmo D/C), × uma linha do razão.

Os relatórios diários e o OCR trazem só o **subtotal por natureza**; só o extrato Bradesco tem lançamento
individual. Itens sem LCTO/cliente/data na grade de composição são esperados.

## 3. Causas — como reconhecer, o que fazer

| Causa | Como reconhecer | Ação |
|-------|-----------------|------|
| Natureza sem regra de classificação | Natureza da base sem conta/histórico correspondente | Cadastrar a regra de classificação |
| Relatório do dia não importado | Natureza zerada na base com valor no razão | Importar o relatório faltante |
| Reimportação | Totais da base em dobro | Reimportar substitui o lote; conferir se o arquivo certo foi usado |
| Lançamento agregado no razão | Uma linha do razão cobre várias naturezas | Nível 3 resolve; senão, conferir manualmente |
| Leitura de OCR | Valor da base diferente do print | Conferir o valor no print original |

## 4. Regras para a explicação

- Citar natureza, data e valor. Não inventar contratos, clientes ou lançamentos.
