# Conciliação Bancária — Base de Conhecimento

## 1. O que é

Confronto entre a movimentação bancária do Protheus e o razão contábil da conta banco:

| Lado | Fonte | Conteúdo |
|------|-------|----------|
| **Extrato** | FINR470 (movimento bancário — SE5 da conta) | Entradas e saídas por data, documento e histórico |
| **Razão** | CTBR400 (razão da conta contábil do banco) | Débitos e créditos da conta |

A conta é escolhida pelo cadastro de bancos (SA6): banco, agência, conta e filial; a conta contábil é a do banco
(`A6_CONTA`). Implementado em `tools/banco/calc_diferencas_banco.py`.

## 2. Regra de casamento

- **Entrada no extrato = débito no razão**; **saída no extrato = crédito no razão**.
- Agrupamento por dia: `dif_entradas = débitos − entradas`, `dif_saidas = créditos − saídas`. Dia conciliado
  quando as duas diferenças são ≤ R$ 0,01.
- Matching individual: documento + valor exato (±0,01), soma de lançamentos do mesmo documento, soma de documentos
  relacionados.

## 3. Causas de diferença — como reconhecer, onde investigar, o que fazer

| Causa | Como reconhecer | Onde investigar no Protheus | Ação |
|-------|-----------------|-----------------------------|------|
| Movimento não contabilizado | Movimento só no extrato | SE5 com `E5_LA` vazio (contabilização off-line pendente) | Rodar a contabilização off-line do financeiro (FINA370) para o período |
| Lançamento manual no razão | Lançamento só no razão, sem documento financeiro | CT2 com LP manual / sem CT2_ORIGEM | Confirmar o lançamento; se for tarifa/juros, registrar o movimento no financeiro |
| Tarifa, IOF, juros sem movimento | Valores pequenos e recorrentes só no razão ou só no extrato | SE5 tipo tarifa; CT2 manual | Lançar o movimento faltante no lado correspondente |
| Data diferente | Mesmo valor/documento em dias diferentes; o total do período bate | `E5_DATA`/`E5_DTDISPO` × `CT2_DATA` | Diferença de data (compensação, disponibilidade); confirmar e conciliar manualmente |
| Transferência entre contas | Entrada e saída do mesmo valor na mesma data em contas de banco diferentes | SE5 `E5_TIPODOC = 'TR'` | Conferir se a contrapartida foi contabilizada na conta certa |
| Estorno | Movimento e estorno de mesmo valor (lado oposto) | SE5 `E5_TIPODOC = 'ES'`, CT2 de estorno | Par se anula; diferença só se um dos lados não tiver o estorno |
| Lançamento consolidado | Um lançamento no razão equivale à soma de vários movimentos do dia | Histórico do CT2 | Conciliado pela soma; citar o valor do dia, não um documento |
| Conta contábil errada | Movimento contabilizado em outra conta | `A6_CONTA` do banco, conta da natureza (`ED_CONTA`) | Reclassificar o lançamento |
| Filial diferente | Movimentos de outra filial no extrato ou no razão | Parâmetro de filial das cargas | Recarregar com a mesma filial dos dois lados |
| Período das cargas diferente | Lançamentos no início/fim do período sem par | Parâmetros data_ini/data_fim | Recarregar com o mesmo período |

## 4. Armadilhas

- Saldo inicial: diferença que já existia no mês anterior aparece em todos os dias; conferir o saldo anterior.
- Cheques: o extrato pode registrar na compensação e a contabilidade na emissão.
- Aplicação e resgate: podem ser contabilizados na conta de aplicação, não na conta movimento.

## 5. Regras para a explicação

- Citar sempre o número do documento quando existir; para diferença só por dia, citar a data e o valor do dia.
- Não inventar documento, banco, data ou conta que não estejam nos dados.
