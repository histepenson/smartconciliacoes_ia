# Conciliação de Fornecedores e Clientes (A Pagar / A Receber) — Base de Conhecimento

## 1. O que é

Confronto, por código de fornecedor/cliente, entre a posição de títulos do financeiro e o saldo contábil:

| Base | Relatório | Papel |
|------|-----------|-------|
| Financeiro | FINR150 (Pagar) / FINR130 (Receber) | Posição dos títulos em aberto na data-base |
| Contábil filtrada | CTBR140 (balancete conta × item) — BRASLIMP: CTBR210 (conta × classe de valor) | Saldo contábil por código |
| Razão geral | CTBR480 | Lançamentos individuais para a análise detalhada |

`diferenca = valor_contabil − valor_financeiro`, agregado por código.

## 2. Código do fornecedor/cliente

- Padrão: `F`/`C` + código + loja, sem separador (ex.: `F01133510` + `0002` → `F011335100002`).
- O CTBR140 pode trazer espaço no lugar do separador (`F01133510 0002`); o sistema remove.
- Na análise detalhada o prefixo C/F é ignorado no matching.
- BRASLIMP: o item contábil é a filial; o código vem na classe de valor (`C00003802`), por isso usa o CTBR210.
- Diferença de formatação de código **não** é causa a citar: a normalização é feita antes do matching.

## 3. Regra contábil

- Inclusão do título (compra/venda) → crédito na conta de fornecedor (débito em clientes).
- Baixa (pagamento/recebimento) → débito em fornecedor (crédito em clientes).
- Saldo do código = créditos − débitos (fornecedor).

## 4. Classificação por código

| Tipo | Significado |
|------|-------------|
| CONCILIADO | Diferença dentro da tolerância |
| SO_FINANCEIRO | Título em aberto sem saldo contábil do código |
| SO_CONTABILIDADE | Saldo contábil sem título em aberto |
| DIVERGENTE_VALOR | Os dois lados têm valor, mas diferentes |

Tolerância: R$ 0,01 no resumo; a análise detalhada por código usa R$ 1,00.

## 5. Causas — como reconhecer, onde investigar, o que fazer

| Causa | Como reconhecer | Onde investigar no Protheus | Ação |
|-------|-----------------|-----------------------------|------|
| Título em outra conta contábil | SO_FINANCEIRO; o título foi encontrado na CT2 em outra conta (`ct2_lancamento.encontrado`) | Conta do fornecedor (`A2_CONTA`/`A1_CONTA`) ou da natureza (`ED_CONTA`) | Reclassificar o lançamento ou corrigir o cadastro |
| Título não contabilizado | SO_FINANCEIRO sem lançamento em nenhuma conta | `E2_LA`/`E1_LA` vazio; contabilização off-line pendente | Rodar a contabilização (FINA370 / CTBANFE para nota de entrada) |
| Baixa não contabilizada | Contábil maior que o financeiro no valor da baixa | SE5 da baixa com `E5_LA` vazio | Contabilizar a baixa |
| Baixa depois da data-base | Título baixado após a data-base ainda aparece em aberto, mas a contabilidade já baixou (ou o contrário) | `E5_DATA` × data-base | Diferença temporal; conferir a data da baixa |
| Adiantamento (PA/RA) | Valor negativo no financeiro ou saldo devedor no fornecedor | Títulos tipo PA/RA e sua conta (adiantamentos costumam ter conta própria) | Conferir se o adiantamento está na conta conciliada |
| Abatimento, NDF/NCC | Diferença igual a um título de abatimento ou devolução | Tipos AB-, NDF, NCC | Conferir compensação e contabilização da devolução |
| Impostos retidos | Diferença igual a PIS/COFINS/CSLL/IRRF/ISS/INSS retidos | Títulos TX gerados na inclusão/baixa | Conferir se os retidos foram contabilizados na conta de impostos e não na de fornecedor |
| Juros, multa, desconto | DIVERGENTE_VALOR no valor de acréscimo/decréscimo da baixa | `E5_VLJUROS`, `E5_VLMULTA`, `E5_VLDESCO` | Conferir a contrapartida dos acréscimos |
| Lançamento manual | SO_CONTABILIDADE sem origem financeira | CT2 sem CT2_ORIGEM do financeiro | Confirmar o lançamento; se indevido, estornar |
| Transferência/reclassificação entre códigos | SO_CONTABILIDADE em um código e SO_FINANCEIRO em outro, mesmo valor | Histórico do lançamento (análise profunda classifica TRANSFERENCIA/RECLASSIFICACAO) | Ajustar o item contábil do lançamento |
| Saldo de implantação | Diferença antiga e estável em vários períodos | Lançamentos de abertura | Ajuste de saldo inicial |

## 6. Regras para a explicação

- Citar sempre o número do título/documento e o código do fornecedor/cliente quando existirem.
- Não inventar conta, título, fornecedor ou valor que não estejam nos dados.
