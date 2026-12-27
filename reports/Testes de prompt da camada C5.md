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

## Políticas para os 11 casos (P4 × P5M × P5F × P5T)

Os mesmos 153 pares, com três variações da P4. Os textos estão em `reports/prompts_c5/`.

- **P4:** remove os 11 casos, como hoje.
- **P5M:** nome distintivo idêntico ou de mesma pronúncia em mercados sem relação vira BAIXA.
- **P5F:** termo laudatório, desgastado ou radical evocativo como destaque das duas marcas, no mesmo mercado ou em mercados próximos, vira BAIXA. O nome genérico do produto continua levando a NENHUMA.
- **P5T:** as duas regras juntas.

Cada célula mostra quantos pares colidem e quantos não colidem naquela faixa (colidem / não colidem).

| Prompt e modelo | ALTA/MEDIA | BAIXA | NENHUMA (removidos) | Colidências mantidas | Ruído tirado |
|---|---|---|---|---|---|
| P4 Haiku | 47 / 8 | 8 / 14 | 11 / 65 | 55 (83%) | 65 (75%) |
| P5M Haiku | 46 / 12 | 16 / 15 | 4 / 60 | 62 (94%) | 60 (69%) |
| P5F Haiku | 47 / 7 | 8 / 14 | 11 / 66 | 55 (83%) | 66 (76%) |
| P5T Haiku | 44 / 10 | 19 / 16 | 3 / 61 | 63 (95%) | 61 (70%) |
| P4 Sonnet | 34 / 7 | 21 / 3 | 11 / 77 | 55 (83%) | 77 (89%) |
| P5M Sonnet | 34 / 7 | 25 / 6 | 7 / 74 | 59 (89%) | 74 (85%) |
| P5F Sonnet | 37 / 7 | 21 / 7 | 8 / 73 | 58 (88%) | 73 (84%) |
| **P5T Sonnet** | **35 / 7** | **27 / 8** | **4 / 72** | **62 (94%)** | **72 (83%)** |
| P4 Opus | 35 / 5 | 21 / 6 | 10 / 76 | 56 (85%) | 76 (87%) |
| P5M Opus | 34 / 6 | 25 / 8 | 7 / 73 | 59 (89%) | 73 (84%) |
| P5F Opus | 34 / 6 | 23 / 11 | 9 / 70 | 57 (86%) | 70 (80%) |
| P5T Opus | 35 / 6 | 27 / 12 | 4 / 69 | 62 (94%) | 69 (79%) |

**Leitura:**
- No Sonnet, P5T salva 7 colidências a mais que a P4 e põe só 5 ruídos a mais na faixa BAIXA. A faixa principal (ALTA/MEDIA) fica igual, com 35 que colidem e 7 que não colidem.
- As 4 colidências que P5T Sonnet ainda remove são +COR × KOR, KATHARINA × KARINA CERÂMICA, INOVA PINTURAS × INOVA RALOS e NUTRALLE × DR NUTRA ONE.
- No Haiku, P5T mantém 95% das colidências, mas põe 10 ruídos na faixa principal e tira só 70% do ruído.
- O Opus não ganha do Sonnet em nenhuma política.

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

## Triagem para reduzir o custo da IA (proposta, dez/2026)

**Medições:**
- **Carteira:** 1.000 marcas sorteadas da RPI 2919 contra a RPI 2920, com a afinidade por mercado ligada. Gerou 5.614 alertas.
- **"Alto" do algoritmo não é certeza.** O nível ALTA com classificação ALTA:
  - reúne 12,5% dos alertas reais (703);
  - reúne 51% do gold set (191 de 373);
  - numa amostra de 40 alertas reais ALTA/ALTA conferida à mão, só 3 a 5 parecem colidência, e vários são do mesmo titular.
  - Mandar o ALTA direto ao relatório, sem IA, poria uns 35 mil alertas quase todos ruído por RPI numa carteira de 50 mil.
- **Nome idêntico na mesma classe** é raríssimo nos alertas reais: 0 de 5.614. Não serve como faixa "direto ao relatório".
- **Mesmo titular nos dois lados:** 2,6% dos alertas. É a própria marca do cliente, não colidência.
- **Pares de nomes repetidos:** com o mesmo par de nomes em classes diferentes, há 4.400 pares únicos em 5.468 alertas. Julgar cada par uma vez economiza cerca de 20%.

**Cascata Haiku → Sonnet,** simulada com as respostas P5T já gravadas:
- O Haiku julga tudo. O que ele classifica como NENHUMA sai, e o resto vai ao Sonnet.

| Configuração | Conjunto de teste (66 colidem / 87 não) | Alertas reais (2 / 58) | Vão ao Sonnet (dos reais) |
|---|---|---|---|
| Só Sonnet | mantém 62, tira 72 | mantém 2, tira 56 | 100% |
| Só Haiku | mantém 63, tira 61 | mantém 2, tira 48 | 0% |
| Cascata | mantém 60, tira 73 | mantém 2, tira 56 | 20% |

- A cascata perde 2 casos fracos que o Sonnet tinha como BAIXA: KMEY × KEMEI e SERVTEC × SERVTEC HR.
- A amostra real é pequena (60 pares) e precisa ser confirmada com uma amostra maior.

**Custo estimado para 50 mil clientes:**
- São cerca de 280 mil alertas por RPI. Tirando o mesmo titular e os pares repetidos, sobram cerca de 218 mil julgamentos.
- O Haiku julga tudo por cerca de US$ 28.
- O Sonnet julga os 20% que sobram por cerca de US$ 113.
- Total de cerca de US$ 140 por RPI, ou cerca de US$ 70 com Batch API (cerca de US$ 3,7 mil por ano). Só com o Sonnet em Batch seriam cerca de US$ 360 por RPI (US$ 19 mil por ano).

### Onde usar a IA: faixas do algoritmo × colidências reais (dez/2026)

**Como foi medido:**
- 1.000 marcas sorteadas contra a RPI 2920, com a afinidade por mercado desligada.
- Os pares de mesmo titular foram tirados antes: sobraram 9.866 alertas.
- Isso foi comparado com as 373 colidências do gold set, todas detectadas pelo algoritmo.
- A precisão foi estimada supondo que 3% dos alertas reais sejam colidência.

| Faixa | % dos alertas | % das colidências do gold | Precisão estimada |
|---|---|---|---|
| Faixas sem nenhuma colidência no gold (15 combinações) | 8% | 0% | ~0% |
| Classificação ALTA | 12% | 55% | ~14% |
| Demais (MEDIA/BAIXA nos níveis ALTA, MEDIA e VIGIAR) | 80% | 45% | 1 a 4% |

**Proposta:**
1. Descartar sem IA as faixas sem colidência. Confirmar antes com uma amostra maior: nas faixas pequenas, ter zero colidências no gold prova pouco.
2. Mandar ao Sonnet a faixa ALTA: tem pouco volume e metade das colidências.
3. Mandar ao Haiku o volume do meio, e ao Sonnet só o que o Haiku mantiver.

**Custo estimado por RPI com 50 mil clientes,** em Batch e julgando cada par de nomes uma vez:

| Opção | Afinidade por mercado desligada | Afinidade por mercado ligada |
|---|---|---|
| Sonnet em tudo | ~US$ 510 | ~US$ 285 |
| Faixas: Sonnet no ALTA, Haiku e depois Sonnet no meio | ~US$ 165 | ~US$ 90 |
| Mais econômica: Sonnet no ALTA e só Haiku no meio | ~US$ 85 | ~US$ 46 |
