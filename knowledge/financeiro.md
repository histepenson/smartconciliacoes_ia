# Conciliação Financeira (A Receber / A Pagar) — Base de Conhecimento

## 1. O que é

Confronto entre a posição de títulos no financeiro (FINR130 = Receber, FINR150 = Pagar) e o saldo/lançamentos contábeis da conta correspondente (CTBR140 = balancete filtrado, CTBR480 = razão geral). Cada código de cliente/fornecedor é agregado e comparado: `diferenca = valor_contabil - valor_financeiro`.

## 2. Threshold de conciliação — ATENÇÃO, há duas regras diferentes no sistema

- **Resumo geral da conciliação** (`services/conciliacao_service.py`, `tools/calc_diferencas.py`): threshold é **R$ 0,01**. `|diferenca| <= 0.01` → conciliado.
- **Análise detalhada por código** (`services/analise_diferencas_service.py::AnaliseDiferencasService`, que é exatamente o motor por trás da classificação CONCILIADO/SO_FINANCEIRO/SO_CONTABILIDADE/DIVERGENTE_VALOR usada no botão "Analisar com IA"): o threshold real no código é **`LIMITE_DIVERGENCIA = 1.00`** (R$ 1,00), não R$ 0,01. Isso é uma divergência conhecida entre a documentação de negócio e o código — ao explicar uma divergência classificada por este serviço, considere R$ 1,00 como o limite real de tolerância, não R$ 0,01.

## 3. Classificação por código (`_classificar_tipo`)

| Tipo | Condição | Significado |
|------|----------|-------------|
| CONCILIADO | `\|diferenca\| <= limite` | Financeiro = Contabilidade dentro da tolerância |
| SO_FINANCEIRO | valor financeiro > 0 e contabilidade == 0 | Existe título no financeiro sem nenhum lançamento correspondente na contabilidade |
| SO_CONTABILIDADE | valor contabilidade > 0 e financeiro == 0 | Existe lançamento contábil sem título correspondente no financeiro |
| DIVERGENTE_VALOR | as duas bases têm valor, mas fora da tolerância | Título e lançamento existem, mas com valores diferentes |

## 4. Causas mais comuns e ações recomendadas

- **SO_FINANCEIRO** — título existe no financeiro mas não foi encontrado na contabilidade filtrada. Causas típicas: (a) título contabilizado em **outra conta contábil** diferente da que está sendo conciliada (ver campo `ct2_lancamento`/`registros_match_financeiro`, que o backend já tenta localizar via busca na CT2 antes de chamar a IA — se `encontrado=true`, cite a conta onde realmente caiu); (b) título **ainda não contabilizado** (lançamento pendente/atrasado); (c) **lançamento manual** feito fora do fluxo padrão, sem vínculo direto ao título. Ação: se encontrado em outra conta, apontar reclassificação; se não encontrado em nenhuma, verificar se a baixa/geração do título já foi lançada no Protheus.
- **SO_CONTABILIDADE** — lançamento contábil sem título correspondente no financeiro. Causas típicas: lançamento manual direto na contabilidade (sem passar pelo módulo financeiro), estorno/reclassificação entre contas, ou título já baixado/excluído do financeiro mas ainda saldado na contabilidade. O sistema tenta uma análise mais profunda (`analisar_so_contabilidade_profundo`) que busca a origem do lançamento no razão geral e classifica o movimento como TRANSFERENCIA, RECLASSIFICACAO, ALOCACAO, LANCAMENTO_AUTOMATICO ou NAO_IDENTIFICADO com base no histórico contábil — use essa classificação quando disponível para dar uma explicação mais específica.
- **DIVERGENTE_VALOR** — título e lançamento existem, mas os valores não batem. Causas típicas: pagamento/recebimento parcial, juros/multa/desconto lançados separadamente, ou erro de digitação de valor. A confiança do match (ALTA/MÉDIA/BAIXA) depende de: código do fornecedor/NF batendo no histórico (ALTA), ou aproximação por valor com tolerância crescente (MÉDIA/BAIXA).

## 5. Regra contábil de base (débito/crédito)

- Geração de título (compra/venda) → lançamento a **CRÉDITO**.
- Baixa de título (pagamento/recebimento) → lançamento a **DÉBITO** (zera o crédito gerado).
- Saldo contábil do código = `total_credito - total_debito`.

## 6. Normalização de código (contexto, não é causa de divergência real)

Os códigos de cliente/fornecedor usam o padrão `C`/`F` + base + loja (sem separador). Diferenças de formatação de código **não devem** ser citadas como causa de divergência para o usuário final — a normalização já é feita antes do matching; se um item aparece como SO_FINANCEIRO ou SO_CONTABILIDADE, a causa é sempre de conteúdo (lançamento ausente/errado), não de formatação de código.

## O que NÃO fazer na análise

- Não inventar número de conta contábil, CFOP, ou nome de fornecedor que não estejam no diagnóstico recebido.
- Não afirmar "diferença de formatação de código" como causa — isso já foi tratado antes do matching chegar aqui.
- Não citar R$ 0,01 como tolerância quando o diagnóstico vier da análise detalhada por código (ver seção 2) — o limite real ali é R$ 1,00.
- Ser conciso: no máximo 2 frases, citando sempre o número de documento/título quando presente na descrição do motivo.
