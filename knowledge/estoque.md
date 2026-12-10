# Conciliação de Estoque (Kardex × Razão) — Base de Conhecimento

## 1. O que é

Confronto entre o Kardex (MATR900, movimentação física valorizada) e o razão contábil da conta de estoque.
O razão vem **sempre** do ZCT2RAZCT5 (particularidade `estoque_razao_ct2razct5`), que traz o LP e a sequência
(CT5) de cada lançamento — necessário para abater as sequências de crédito de imposto e decodificar a CT2_KEY.
Não confundir com o módulo de Estoque (NF-e SEFAZ e saldos).

## 2. Regra de casamento

- Entradas (DE0–DE7, PR0, DEV, CFOP < 5000) × **débito**; saídas (RE0–RE7, CFOP ≥ 5000) × **crédito**.
- Agrupamento por `codigo_movimento`; `diferenca = razão − kardex`; origem SO_RAZAO / SO_KARDEX / AMBOS.
- Matching individual: CT2_KEY decodificada pelo layout do LP (cadastro Admin → LP × CT2_KEY); depois
  (data + CF + valor) aglutinado; 2ª passada por valor no mesmo grupo; 3ª passada por compensação de saldo do grupo.
- A CT2_KEY muda por LP: compra (ex.: 641/681) = DOC+SERIE+FORNECE+LOJA+COD+ITEM; venda (678) =
  DOC+SERIE+CLIENTE+LOJA+COD+ITEM; estoque puro (666/668/670/672) = COD+LOCAL+DTOS(EMISSAO)+NUMSEQ.
- CT2_ORIGEM antigo "650-002 ..." e novo "01/010101 -LP650-031-U:..." são lidos pelos dois formatos.

## 3. Crédito de imposto abatido

Na entrada, o Kardex registra o custo **líquido** de impostos recuperáveis; o razão debita o valor bruto e credita
ICMS/PIS/COFINS em sequências próprias do LP. As sequências cadastradas como `sequencias_credito_imposto` são
abatidas do razão. Sequência de imposto não cadastrada → razão maior que o Kardex no valor do imposto.

## 4. Causas — como reconhecer, onde investigar, o que fazer

| Causa | Como reconhecer | Onde investigar | Ação |
|-------|-----------------|-----------------|------|
| Reclassificação de conta | "Consultar" acha o lançamento/movimento em outra conta | Conta do produto/TES | Não é divergência real; corrigir a conta se indevida |
| LP sem layout de CT2_KEY | Lançamentos do LP não casam por chave (motivo `lp_sem_layout_cadastrado`) | Admin → LP × CT2_KEY | Cadastrar o layout (skill configurar-ct2key-lp) |
| Sequência de imposto não abatida | Razão maior que o Kardex ≈ ICMS/PIS/COFINS das entradas | Sequências do LP no CT5 | Cadastrar a sequência como crédito de imposto |
| Movimento sem contabilização | SO_KARDEX (motivo `sem_lancamento_contabil`) | Contabilização de estoque/custo médio (MATA330/MATA331) e off-line de notas | Rodar a contabilização do período |
| Lançamento sem movimento físico | SO_RAZAO (motivo `sem_movimento_fisico`) | CT2 manual ou de outra rotina | Confirmar o lançamento manual |
| Recálculo do custo médio | Diferenças em RE/CPV no fechamento | Custo médio refeito após a contabilização | Recontabilizar após o recálculo |
| Data diferente | Mesmo valor em datas diferentes no mesmo grupo | Data do movimento × data contábil | Conciliado pela 2ª passada; senão, conferir a data |
| Devolução classificada diferente | DEV no Kardex × RE0 no razão (ex.: BRASLIMP "DEV.998-RE0-") | Histórico `<TIPO>.<TM>-<CF>-` | O código do histórico (RE0) prevalece |

## 5. Particularidades

- BRASLIMP: layout de CT2_KEY cadastrado; Protheus de dev e prod diferentes (filial 4 × 6 dígitos).
- Rancheiro: razão via CT2RAZCT5 com crédito de imposto abatido.

## 6. Regras para a explicação

- Citar produto, documento, LP e sequência quando existirem. Não inventar conta, produto ou valor.
