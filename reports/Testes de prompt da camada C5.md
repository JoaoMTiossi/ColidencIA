# Testes de prompt da camada C5 (filtro final por IA)

## O que foi testado

- **Conjunto de teste:** 153 pares, 66 que colidem e 87 que não colidem.
  - 43 casos de uso comum tirados da jurisprudência: 14 colidem e 29 não colidem.
  - 50 positivos do gold set do escritório.
  - 60 alertas reais da RPI 2920, rotulados por um juiz cego: 2 colidem e 58 são ruído.
- **Prompts:**
  - P0: o prompt de produção atual, com a especificação cortada em 200 caracteres.
  - P2, P3 e P4: prompts novos com procedimento em etapas, especificação de 600 caracteres e o campo "analise" antes da classificação. Os textos estão em `reports/prompts_c5/`.
  - Os exemplos dos prompts foram conferidos para não repetir nenhuma marca do conjunto de teste.
- **Modelos:** Haiku 5.5, Sonnet 5.6 e Opus 5.5.
- **Lotes:** de 20 pares, como na produção.
- **Métrica:** a de produção. Só NENHUMA remove o par; BAIXA fica como alerta.

> **Importante:** a produção roda hoje no Haiku 4.5 (`ANTHROPIC_MODEL` padrão), que **não** entrou no teste. As linhas "Haiku" abaixo são do Haiku 5.5.
>
> **Limitação:** os testes rodaram por agentes, no lugar de chamadas diretas à API. Os números são aproximados. Antes de trocar a produção, convém rodar um piloto curto direto na API.

## Resultados

| Prompt e modelo | Colidências mantidas (de 66) | Ruído tirado (de 87) | Uso comum: não colidem tirados (de 29) |
|---|---|---|---|
| P0 Haiku 5.5 | 64 (97%) | 34 (39%) | 1 |
| P0 Sonnet 5.6 | 62 (94%) | 59 (68%) | 9 |
| P0 Opus 5.5 | 54 (82%) | 64 (74%) | 11 |
| P2 Haiku 5.5 | 56 (85%) | 63 (72%) | 14 |
| P2 Sonnet 5.6 | 55 (83%) | 71 (82%) | 16 |
| P2 Opus 5.5 | 53 (80%) | 70 (80%) | 15 |
| P3 Haiku 5.5 | 54 (82%) | 65 (75%) | 13 |
| P3 Sonnet 5.6 | 53 (80%) | 75 (86%) | 19 |
| P3 Opus 5.5 | 52 (79%) | 78 (90%) | 20 |
| P4 Haiku 5.5 | 55 (83%) | 65 (75%) | 14 |
| P4 Opus 5.5 | 56 (85%) | 76 (87%) | 20 |
| **P4 Sonnet 5.6** | **55 (83%)** | **77 (89%)** | **20** |
| **P4 Sonnet 5.6 (repetição)** | **55 (83%)** | **78 (90%)** | **20** |

- **Estabilidade:** P4 no Sonnet repetido deu a mesma decisão de remover ou manter em 152 dos 153 pares.
- **Opus:** não supera o Sonnet em nenhuma versão. Na P4 os dois empatam: o Opus mantém 1 colidência a mais e tira 1 a 2 ruídos a menos, custando o dobro.

### P4 Sonnet 5.6 por faixa de prioridade

| Faixa | Colidem | Não colidem |
|---|---|---|
| ALTA ou MEDIA | 34 | 7 |
| BAIXA | 21 | 2 a 3 |
| NENHUMA (removidos) | 11 | 77 a 78 |

Os 7 casos de ALTA/MEDIA que não colidem são todos de jurisprudência difícil, em que os tribunais deixaram as marcas conviverem:
- EBONY × ÉBANO & MARFIM
- AFIX × AKFIX
- FUNCHICÓLIC × FUNCHICÓREA
- FEIJU GOURMET × FEIJU GOIÂNIA
- ELLE × ELLE ELLA
- COLORÊ × YOPA COLORES
- TIA MATILDA × MATHILDA SPICY

Proposta: mostrar BAIXA no relatório como **alerta de baixa prioridade**, separado de ALTA/MEDIA.

## As 11 colidências do gold set que P4 remove

São conflitos de política, não erros de leitura:

- **Nome igual ou quase igual em mercados sem relação (6):**
  - RIOBRANCO × RIO BRANCO: remédios × livros.
  - KMEY × KEMEI: perfumes × utensílios.
  - WG × WG: suplementos × brinquedos.
  - MT VIAGENS × MT CAÇAMBA.
  - +COR × KOR: tintas × roupas.
  - NUTRALLE × DR NUTRA ONE.
- **Só termo fraco em comum (3):**
  - TOP × TOP SENSE.
  - REAL ATIVOS × REAL PREVIDÊNCIA.
  - INOVA PINTURAS × INOVA RALOS.
- **Radical de farmácia (2):**
  - MAG EXPECTOR × MAG-3 COMPLEX.
  - REUMAPLUS × REUMALAN.

## Custo estimado

Os tokens foram estimados pelo tamanho do texto: cerca de 8.300 tokens de entrada e 3.500 de saída por lote de 20 pares, já contando o raciocínio do modelo.

Preços: tabela de preços por milhão de tokens em dez/2026.

| Modelo | Entrada / saída por milhão | Custo por 1.000 pares | Com Batch API (−50%) |
|---|---|---|---|
| Haiku 5.5 | US$ 0,10 / 0,50 | ~US$ 0,13 | ~US$ 0,07 |
| Haiku 4.5 (produção hoje, prompt P0) | US$ 1 / 5 | ~US$ 0,75 | ~US$ 0,40 |
| Sonnet 5.6 | US$ 2 / 10 | ~US$ 2,60 | ~US$ 1,30 |
| Opus 5.6 | US$ 4 / 20 | ~US$ 5,10 | ~US$ 2,60 |

Escala: 1.200 marcas vigiadas contra uma RPI geraram de 6,8 mil alertas (com afinidade de mercado) a 11,8 mil (sem ela).
- No Sonnet, isso dá de US$ 18 a 30 por RPI, ou de US$ 9 a 15 com Batch.
- No Haiku 5.5, dá de US$ 1 a 1,50.

## Ao implementar

- No Sonnet 5.6, o raciocínio do modelo não pode ser desligado e conta no `max_tokens`. O valor atual (200 + 120 por par) cortaria a resposta: é preciso subir o limite e usar esforço baixo.
- O campo "analise" é novo no JSON. O executor precisa aceitá-lo, ou ignorá-lo.
