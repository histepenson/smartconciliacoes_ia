# Conciliação de Estoque (Kardex × Razão CTBR400) — Base de Conhecimento

## 1. O que é

> Esta é a "Conciliação de Estoque" do menu Conciliações. Não confundir com o módulo de Estoque (cadastro de produtos, NF-e, saldos). Compara o Kardex (MATR900) com o razão contábil de estoque (CTBR400).

Implementado em `tools/estoque/calc_diferencas_estoque.py`.

## 2. Códigos de movimento

- Entrada (`DE0`–`DE7`, `PR0`, `DEV`, CFOPs < 5000) → comparado com **Débito** no razão.
- Saída (`RE0`–`RE7`, CFOPs >= 5000) → comparado com **Crédito** no razão.

## 3. Classificação por grupo (`codigo_movimento`)

```
diferenca     = valor_razao - valor_kardex
status        = "CONCILIADO" se |diferenca| <= 0.01, senão "DIVERGENTE"

origem:
- "SO_RAZAO"  se valor_kardex == 0
- "SO_KARDEX" se valor_razao == 0
- "AMBOS"     caso contrário
```

## 4. Matching em 3 passadas

1. Aglutina por `(data, cf)` somando valores, compara Kardex × Razão.
2. 2ª passada: reconcilia pendências remanescentes por valor aproximado (mesmo `codigo_movimento`), ignorando data/CF — cobre inconsistência de data.
3. 3ª passada (compensação por saldo): se o total pendente dos dois lados bate (`|total_so_kardex - total_so_razao| <= 0.01`), o grupo é considerado conciliado mesmo sem match individual exato.

## 5. Causas mais comuns e ações recomendadas

- **SO_KARDEX** (movimento existe no estoque físico mas não no razão contábil) — causa típica: lançamento contábil do movimento de estoque ainda não feito, ou lançado em outro grupo/código de movimento. Ação: verificar se o lançamento contábil de custo/estoque foi processado para o período.
- **SO_RAZAO** (lançamento contábil existe mas sem movimento correspondente no Kardex) — causa típica: ajuste contábil manual sem contrapartida física, ou movimento de estoque registrado em outro período/CFOP.
- **Diferença de data entre Kardex e razão** — o Kardex e a contabilização podem ocorrer em datas diferentes (ex.: nota processada no Kardex num dia e contabilizada no dia seguinte). A 2ª e 3ª passada do matching já tentam absorver isso automaticamente; se ainda restar pendência após essas passadas, é provável que o valor realmente não tenha contrapartida no período.

## O que NÃO fazer na análise

- Não inventar código de movimento, CFOP ou data que não estejam no diagnóstico.
- Ser conciso: no máximo 2 frases, citando o grupo/`codigo_movimento` e o valor da diferença.
