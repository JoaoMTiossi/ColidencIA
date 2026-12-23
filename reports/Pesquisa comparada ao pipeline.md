# Pesquisa comparada ao pipeline: o que fica e o que muda

*23/12/2026 — compara o relatório "Colidência de marcas e termos comuns" com o código do branch `claude/affectionate-babbage-al9gw` e registra os testes feitos depois da pesquisa.*

## Resumo

- **O problema dos termos comuns tinha causa precisa, e ela está corrigida.** Na C4, o par AÇAÍ DO ZÉ × AÇAÍ DO JOÃO era reprovado pelo elemento distintivo (ZÉ × JOÃO, similaridade 0). Mas voltava por duas "válvulas de escape" que medem o nome inteiro, onde AÇAÍ conta: fonética ≥ 0,85 ou especificação ≥ 0,90. O novo **portão de resíduo** (`app/pipeline/portao_residuo.py`) fecha essa porta. Quando o único ponto em comum é termo que nomeia o produto, nacionalidade ou UF, decide o resto da marca. É a regra do Manual (BRASIL TELECOM × OI TELECOM não colidem).
- **O ruído real é maior que o dos termos comuns.** Em dados reais (1.200 marcas da RPI 2919 contra a RPI 2920), o pipeline gerou **36.945 alertas, cerca de 31 por marca**. O portão remove 68% deles, e nenhum dos 115 removidos julgados às cegas era colidência. Mas os que sobram ainda são quase todos ruído (1 colidência em 65 mantidos julgados). As duas fontes principais desse ruído restante são:
  - a afinidade por classe, generosa demais;
  - a fonética Metaphone, que apaga vogais.
- **A calibração anterior otimizou só o recall.** O `gold_set.csv` tem 378 pares e **nenhum negativo**, então a "precisão 1,00" não media nada. Cada ajuste que recuperou um positivo (de 59% até 99% de recall) abriu uma válvula que ninguém mediu contra negativos. O novo `app/data/gold_set_uso_comum.csv`, com 29 negativos, mostrou que o pipeline acertava **1 de 29**.
- **Algumas peças da pesquisa já existiam de forma parcial.** A regra inversa já está na C4 (portão 2D) e o agrupamento de vigilância já está no relatório. Há até um vocabulário desgastado por classe minerado das RPIs (`vocab_descritivo_corpus.json`). Faltava fazer o termo do produto parar de compensar a diferença do elemento distintivo.
- **Uma contradição interna precisa de decisão.** A C4 mantém de propósito "TOP × TOP SENSE" e "MEGA × MEGA" como vigilância, porque o gold set pede. Já o prompt da C5 (critério 6) manda a IA classificar exatamente esses pares como NENHUMA. Cada camada segue uma política diferente.

## Os números

| Teste | Antes | Com o portão | Observação |
|---|---|---|---|
| Gold set do escritório (375 positivos detectáveis) | 375 | **373** | Perde BOUTIQUE DOS CACHORROS × BOUTIQUE DOS PETS (2 classes), que dependem de CACHORROS ≈ PETS |
| Conjunto de uso comum, negativos corretos (29) | 1 | **17** | Todos os casos "PRODUTO + nome" corretos |
| Conjunto de uso comum, positivos (14) | 13 | **13** | O que falta é REI DO CHÁ × KING OF TEA (tradução), que o pipeline nunca pegou |
| RPI 2919 (1.200 marcas) × RPI 2920, alertas C1–C4 | 36.945 | **11.845** | −68% |
| Julgamento cego dos removidos (115 pares, IA examinadora com os critérios do Manual) | — | **0 colidências** | 114 sem colidência, 1 duvidoso (SOU PRODUTOR × SUPERPRODUTORES) |
| Julgamento cego dos mantidos (65 pares) | — | 1 colidência, 2 duvidosos | A única colidência real (ELO BRUTO × ELO BRUTO) foi mantida |
| Ponta a ponta, 300 marcas, sem IA | 18.061 | **5.267** | −71%; os 12.855 removidos ficam na aba de auditoria |

O conjunto de uso comum foi usado para desenhar as regras, então os números dele são otimistas. A validação independente é a da RPI real com julgamento cego: as regras não foram ajustadas a esses pares.

## Camada a camada

| Peça | Como está | O que a pesquisa diz | Veredito | Feito / próximo passo |
|---|---|---|---|---|
| **C0 – `COMPLEMENTOS_DESCRITIVOS`** (288 termos: AÇAÍ, PIZZARIA, BARBEARIA, ODONTO…) | Usada para extrair o núcleo | O termo que nomeia o produto é necessário/descritivo e não sustenta colidência sozinho (Manual 5.9.3, 5.9.9) | **Faz sentido** | Agora é a base do portão |
| **C0 – `ELEMENTOS_DESGASTADOS`** (206 termos) | Uma lista só para todas as classes, misturando laudatórios (MEGA, TOP, KING) com setor (CLÍNICA, LOGÍSTICA, SOFTWARE) | Desgaste é a "frequência em marcas registradas de terceiros **no segmento**" (Manual 5.11.1): depende da classe e se conta por titular | **Parcial** | O portão trata separado os termos de setor; os laudatórios seguem como vigilância. Próximo: frequência por classe calculada no registro |
| **C0 – `idf_corpus.py`** (peso sobre as descrições da Nice) | AÇAÍ, PIZZA e BARBEARIA recebem 0,963, quase distintivos | A Nice descreve produtos, não marcas; desgaste se mede nas marcas | **Não faz sentido** como medida de desgaste | Trocar pela frequência no registro/RPI. O efeito hoje é quase nulo (próxima linha) |
| **C2 – crédito de token desgastado × IDF** (c9e8d14) | 0,62 × `peso_idf`, mas com piso 0,97 | — | **Sem efeito prático**: o piso 0,97 anula o peso | Manter só se o IDF for recalculado no registro |
| **C2 – Metaphone PT-BR** | Busca e pontuação usam o mesmo código consonantal | Fonética serve para gerar candidatos; para decidir, precisa de mais resolução | **Faz sentido na busca, não na decisão**: AYRO = ARIA = "AR", NICHO = NEXIA = "NX", MD = MODO | O portão usa uma fonética que preserva vogais (PHATO = FATO, ESSE = EZZE, LIQUOVEM ≈ LYKORVEN; AYRO ≠ ARIA). Próximo: usá-la também nos scores da C4 |
| **C1 – nome/núcleo idêntico** | Direto para o relatório depois da C3 | Reprodução do conjunto colide; núcleo idêntico extraído só de termo fraco, não | **Faz sentido** | O portão agora também roda na C1 (6 de 91 removidos na RPI real, todos corretos) |
| **C3 – afinidade** | Matriz classe × classe (`especificacoes_correlatas.csv`: "expert", "collisions_config" e "nice_itens") com piso 0,60 de `COLLISIONS`; a classe 35 vale 0,70 contra tudo; TF-IDF como apoio (embeddings indisponíveis) | Afinidade se decide item a item, pelos 8 critérios; a classe só delimita a busca; não existe matriz oficial | **Maior fonte de ruído que resta.** JOPITAM (massas × transporte de cargas) vira ALTA porque 30↔39 = 0,60 | Tarefa seguinte (abaixo). As tabelas item a item do repo (`correlacoes_itens.csv`, `tabela_correlacoes.csv`) não são do INPI: foram geradas por TF-IDF e a produção não as usa |
| **C4 – SAW + regra inversa 2D + portões** | Já não é puramente compensatória | Afinidade não pode compensar núcleos diferentes (Manual 5.11: afinidade só depois do cotejo dos conjuntos) | **Parcial**: as válvulas `s_fon ≥ 0,85` e `s_spec ≥ 0,90` medem o nome inteiro e deixam o termo comum voltar | O portão fecha a válvula para termos de produto |
| **C4 – vigilância de desgastado idêntico** (TOP × TOP SENSE, MAX EVENTOS × MAX MUSIC) | Mantém o par como VIGIAR | Juridicamente fraco (CP5: coincidência só em elemento fraco não gera confusão), mas é uma prática legítima de vigilância | **Faz sentido como política do escritório**, desde que não suba para ALTA/MÉDIA | Mantido. O relatório já agrupa essas linhas (52aab7c) |
| **C5 – prompt** | O critério 6 manda NENHUMA para pares de desgastado | O Manual tem exceções (conjunto reproduzido, termo fraco como elemento principal das duas, conjunto muito semelhante) | **Contradiz a C4** e não fala de termo de produto | Decidir a política (pergunta abaixo) e alinhar o prompt |
| **Gold set** | 378 positivos, 0 negativos | Medir com negativos difíceis e com recall dentro de um orçamento de alertas | **Insuficiente para medir precisão** | Criado `gold_set_uso_comum.csv` (separado, com fonte de cada par) e teste próprio |

## Descobertas dos testes com dados reais

1. **Volume.** Cerca de 31 alertas C1–C4 por marca da carteira numa única RPI. A C5 tem orçamento de `MAX_PARES_IA = 15000` pares e, acima disso, simplesmente não julga o excedente. Cortar antes da IA reduz custo e o risco de a fila estourar.
2. **Palavras curtas.** Sem vogais, o Metaphone faz palavras curtas diferentes virarem iguais. No julgamento cego, várias das ALTA mantidas eram desse tipo (FESTIVAL SAMBA-SE × SOU ENCHANTÉE, MD ASSESSORIA × MODO LEGISTA, Instituto Mãe Lalu × MOAI). O portão agora exige igualdade, uma letra a mais ou a menos, ou o mesmo som com vogais.
3. **A classe 35 casa com tudo.** Boa parte dos mantidos sem colidência tem classes sem afinidade real: vestuário × gestão, cardiologia × material de construção, cursos × incorporadora. Isso é C3 e não se resolve com nomes.
4. **Elemento dominante.** Palavra secundária de slogan longo casava com a cabeça da outra marca. O portão passou a exigir que o par semelhante envolva um dos dois primeiros tokens distintivos de pelo menos uma das marcas.

## O que o portão não resolve (e não tenta)

- **Marca idêntica sem afinidade** (JOPITAM alimentos × logística): é da C3.
- **Desgaste que só o registro mostra** (MC em alimentação, FASHION WEEK em eventos, FIX em adesivos, FUNCHI em chás): exige a frequência por classe contando titulares. Testei usar o `vocab_descritivo_corpus.json` já existente como termo fraco. Cortaria só mais 460 alertas e perderia 9 positivos do gold set (IMPÉRIO, que é desgastado na 43 mas o escritório vigia). Ficou de fora.
- **Tradução e sinonímia** (REI DO CHÁ × KING OF TEA; BOUTIQUE DOS CACHORROS × BOUTIQUE DOS PETS).
- **Negativos de jurisprudência que dependem de juízo fino** (BONE × CONE, AFIX × AKFIX, ELLE × ELLE ELLA). Para vigilância, alertar esses pares é aceitável: são casos que foram a julgamento.
- **Marcas mistas e figurativas**: o sistema é nominativo.

## Próximos passos, em ordem

1. **Afinidade por especificação (C3).** É o pedido seguinte da revisão. A especificação deve prevalecer sobre a classe; `COLLISIONS` deixa de ser piso; a classe 35 deixa de valer 0,70 contra tudo; a tabela de afinidade vai sendo construída item a item, em ciclos de trabalho e revisão.
2. **Alinhar a política de laudatórios entre C4 e C5** (decisão do escritório).
3. **Frequência de termos por classe no registro**, contando titulares distintos, a partir dos XMLs da RPI (cada edição tem cerca de 9 mil publicações).
4. **Fonética com vogais também nos scores da C4**, sem mexer na busca da C2.
5. **Níveis A/B/C no relatório** e medida de recall dentro de um orçamento de alertas.

## Como desligar e auditar

- `PORTAO_RESIDUO_ATIVO=0` desliga o portão. `PORTAO_RESIDUO_TAU` (padrão 0,82) é a similaridade mínima entre os elementos distintivos.
- Todo par removido vai para a aba **"Removidos (termo comum)"** do Excel, com o motivo ("coincidência só em termo fraco", "elementos distintivos diferentes (similaridade 0,48)" etc.). A contagem aparece no Resumo.
- Testes: `app/tests/test_portao_residuo.py` cobre casos do Manual, guarda de palavra curta, conjunto de uso comum e gold set pelo caminho completo de produção.
