# Conciliação Bancária — Base de Conhecimento

## 1. O que é

Confronto entre o extrato bancário (FINR470) e o razão contábil da conta banco (CTBR400). Implementado em `tools/banco/calc_diferencas_banco.py`.

## 2. Regra de equivalência

```
Entrada no extrato  = Débito no razão
Saída no extrato    = Crédito no razão
```

## 3. Agrupamento por dia

Extrato e razão são agrupados por dia (`DD/MM/YYYY`):

```
dif_entradas = debitos_razao - entradas_extrato
dif_saidas   = creditos_razao - saidas_extrato
```

Um dia é conciliado quando `|dif_entradas| <= 0.01` **e** `|dif_saidas| <= 0.01`. Threshold de R$ 0,01 é o mesmo usado no resumo geral (diferente do caso financeiro, aqui não há a divergência de 1.00 documentada em outro lugar).

## 4. Matching individual

Além do agrupamento por dia, o sistema tenta casar registro a registro por número de documento e valor:
- Match exato (documento + valor, tolerância 0,01)
- Match por soma de valores do mesmo documento (várias parcelas/lançamentos do mesmo documento somando o valor do extrato)
- Match por soma de documentos relacionados

## 5. Causas mais comuns e ações recomendadas

- **Documento ausente de um lado** — o lançamento existe no extrato mas não no razão (ou vice-versa). Causa típica: lançamento bancário ainda não contabilizado (atraso no lançamento contábil) ou tarifa/juros bancário lançado só no extrato sem contrapartida contábil. Ação: verificar se o lançamento contábil correspondente já foi feito no período.
- **Valor divergente no mesmo documento** — o documento aparece nos dois lados mas com valores diferentes. Causa típica: uma das partes lançou valor bruto e a outra valor líquido de tarifa, ou houve estorno parcial. Ação: conferir se há tarifa/IOF/desconto que explique a diferença.
- **Dia com diferença mas sem documento específico identificado** — quando o desbalanceamento é por dia e não por documento individual, pode ser causado por lançamentos consolidados (várias transações do dia agrupadas em um único lançamento contábil) — cite o valor total do dia, não tente inventar um documento específico se ele não estiver no diagnóstico.

## O que NÃO fazer na análise

- Não inventar número de documento, banco ou data que não estejam no diagnóstico recebido.
- Sempre citar o número de documento quando presente na descrição do motivo (nunca resumir só pelo valor).
- Ser conciso: no máximo 2 frases.
