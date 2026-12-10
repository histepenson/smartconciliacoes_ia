# Conciliação de Impostos — Base de Conhecimento

## 1. O que é

Confronto, nota a nota, entre:

| Lado | Fonte | Conteúdo |
|------|-------|----------|
| **Razão** | CT2RAZCT5 (razão da conta de imposto) | Lançamentos a débito e crédito da conta analisada, com CT2_KEY, LP (CT5) e lote |
| **SFT** | SFTENT (livro fiscal) | Itens das notas de entrada e saída, com os valores de cada imposto |

O casamento é feito pela CT2_KEY (filial + NF + série + cliente/fornecedor [+ produto na saída]) contra o SFT,
comparando o valor do imposto do SFT com **um lado** do razão (débito ou crédito), definido pela regra do imposto.

## 2. Cadastro de regras de impostos (admin)

Tabela `concilia.imposto_regra`, válida para todas as empresas. Cada regra define:

- **coluna do SFT** (ex.: `valicm`, `valpis`, `valins`) e coluna extra somada na saída (DIFAL: `vfcpdif`);
- **lado do razão** por tipo de movimento (entrada, saída, todos). Vazio em "todos" = exige escolher Entrada/Saída;
- **tipo de movimento forçado** (ex.: DIFAL entrada);
- **filtros** de nota (campo, operador igual/diferente/preenchido/vazio, valor), gerais, só entrada ou só saída.

Lados padrão:

| Imposto | Entrada | Saída |
|---------|---------|-------|
| ICMS, IPI, PIS, COFINS, ICMS-ST | Débito (a recuperar) | Crédito (a recolher) |
| DIFAL | Crédito (sempre entrada) | — |
| INSS (FT_VALINS) | Crédito (retido a recolher) | Débito (retido pelo tomador, a compensar) |
| ISS | Crédito | Crédito |

**ISS** (validado em FISXAPURA/MATXFIS): valor = `FT_VALICM` das notas com `FT_CODISS` preenchido.
Retido quando `FT_RECISS = "1"` (vem de `A1_RECISS` / `A2_RECISS`). Entrada usa ISS retido; saída o não retido.

## 3. Causas de diferença e ação

| Causa | Como reconhecer | Ação |
|-------|-----------------|------|
| Emissão e estorno | Mesma NF com lançamento no lado da regra e estorno de mesmo valor no lado oposto (LP de emissão x LP de exclusão, ex.: 610/003 e 630/003) | Nenhuma: nota cancelada não está no SFT; o par se anula no saldo |
| Lado invertido | Total do SFT bate com o lado oposto do razão | Corrigir o lado no cadastro de regras |
| Períodos diferentes | Carga do razão e do SFT com datas diferentes | Recarregar os dois com o mesmo período |
| Lote filtrado | Notas do SFT sem lançamento e carga do razão com filtro de lote | Recarregar o razão sem lote (vazio = todos) ou com todos os lotes (separados por vírgula) |
| Nota fora da regra | NF no SFT mas excluída por tipo de movimento, exportação ou filtro (CODISS/RECISS) | Conferir tipo de movimento na tela e filtros da regra |
| Nota não contabilizada | NF no SFT sem lançamento na conta | Verificar contabilização off-line (CTBANFE/CTBANFS), LP/conta da TES |
| Valor divergente | NF nos dois lados com valores diferentes | Conferir alíquota/base, itens sem o imposto, nota complementar, lançamento manual |
| Nota dividida | Vários lançamentos da NF somam o valor do SFT | Usar o match manual |
| Arredondamento | Diferença até R$ 1,00 | Aceitar ou ajustar manualmente |

## 4. Particularidades

- O histórico do lançamento costuma trazer `NF.<número>`; a CT2_KEY começa pela filial (4 ou 6 posições).
- Lançamentos com CT2_KEY vazia não casam automaticamente: usar o match manual da tela.
- O razão pode ter vários lotes para o mesmo imposto (ex.: INSS em 008820 e 008850).
