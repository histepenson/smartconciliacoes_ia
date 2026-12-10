# Conferência da Folha — Base de Conhecimento

## 1. O que é

Confere 12 contas contábeis da folha de pagamento (Rancheiro e Ander) contra o razão. Para cada conta, uma
consulta validada pelo analista (ZFOLPAGAPI) calcula o **total esperado** — quanto foi baixado/pago no período —
a partir de títulos do contas a pagar (SE2) e, em duas contas, também da ficha financeira da folha (SRD).

| Situação | Conta |
|----------|-------|
| Empréstimo a funcionário | 11203004 |
| Adiantamento de férias | 11203006 |
| Adiantamento de rescisão | 11203009 |
| FGTS | 21102004 |
| IRRF | 21102007 |
| INSS | 21102010 |
| FGTS rescisório | 21102013 |
| Contribuição assistencial | 21102015 |
| Salário | 21103001 |
| Férias a pagar | 21103009 |
| Pensão alimentícia | 21103011 |
| PLR | 21103013 |

## 2. Regra

- **Saldo do razão = débito − crédito** dos lançamentos da conta no período (a baixa de um passivo é débito);
  comparado com o total esperado. A diferença é mostrada em valor absoluto.
- Datas e competências são derivadas do período escolhido na tela, com deslocamento por situação
  (ex.: competência anterior para encargos).

## 3. Causas — como reconhecer, onde investigar, o que fazer

| Causa | Como reconhecer | Onde investigar | Ação |
|-------|-----------------|-----------------|------|
| Título baixado sem contabilização | Esperado maior que o razão | SE2/SE5 com `E5_LA` vazio | Contabilizar a baixa |
| Folha não integrada à contabilidade | Razão sem lançamentos da competência | Integração da folha (GPEM110) | Rodar a integração contábil da folha |
| Baixa em outra competência | Diferença que se inverte no mês seguinte | Data de baixa × período | Diferença temporal |
| Título de outra natureza/conta | Esperado não encontra o título | Natureza do título (`E2_NATUREZ`) | Corrigir a natureza ou a conta |
| Lançamento manual | Razão maior sem título correspondente | CT2 manual | Confirmar o ajuste |
| Rescisão/férias pagas fora da folha | Diferença em adiantamentos | SRD × SE2 | Conferir o pagamento avulso |

## 4. Regras para a explicação

- Citar a situação, a competência e os títulos quando existirem. Não inventar valores ou contas.
