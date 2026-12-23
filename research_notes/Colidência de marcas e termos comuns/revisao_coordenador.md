# Revisão crítica do coordenador (verificações sobre as entregas dos pesquisadores)

Notas do coordenador da pesquisa, feitas conferindo as afirmações dos pesquisadores contra o código do ColidencIA (branch `claude/affectionate-babbage-al9gw`, commit `de4d41e`) e contra os textos-fonte baixados. Têm precedência sobre as notas dos pesquisadores quando houver conflito.

## 1. Correção sobre o IDF atual (algoritmos_termos_comuns.md)

A nota diz que o IDF atual faz TOP, MEGA, KING e GOLD "parecerem altamente distintivos". **Isso está errado para essas palavras**: verificado em `app/utils/idf_corpus.py`, qualquer token da lista manual `ELEMENTOS_DESGASTADOS` cai direto no piso 0,5. Medido em 23/12/2026:

| token | peso_idf atual |
|---|---|
| top, mega, king, gold, cafe, casa, brasil | 0,5 (piso, via lista manual) |
| acai, pizza, barbearia | 0,963 |
| burger, ze, joao, viking, jopitam | 1,0 |

O diagnóstico de fundo da nota **está certo e é o mais grave**: palavras que nomeiam o próprio produto (AÇAÍ, PIZZA, BARBEARIA, BURGER) recebem peso quase integral, porque o corpus é o vocabulário de Nice, não o registro de marcas. Além disso, a escala [0,5; 1,0] somada ao piso de segurança `PISO_PESO_DESGASTADO_GATE = 0,97` na C2 faz o IDF quase não ter efeito prático hoje.

## 2. Falha estrutural do gold set atual

`app/data/gold_set.csv` (378 pares) contém **apenas pares que colidem** (resultado do teste em 23/12/2026: TP=375, FP=0, FN=3, **TN=0**). A "precisão 1,00" reportada nas rodadas de calibração anteriores é um artefato: não há nenhum par negativo onde o algoritmo pudesse errar. Toda a calibração anterior otimizou apenas recall — coerente com o problema crônico de poluição por termos comuns. O mesmo defeito foi encontrado pelo pesquisador de algoritmos num estudo brasileiro (tese IFPI 2023, que usou só marcas indeferidas). Conclusão: é indispensável montar um conjunto de pares negativos (não colidem), e a métrica principal deve ser recall a um orçamento fixo de alertas.

## 3. Sondagem do pipeline atual com pares de uso comum (23/12/2026)

Pipeline C1–C4 atual (mesma função usada pelo teste do gold set), especificações de mesmo ramo:

| Par | Esperado | Resultado atual | Núcleos extraídos |
|---|---|---|---|
| AÇAÍ DO ZÉ × AÇAÍ DO JOÃO | não colide | MÉDIA (score 0,67) | ze × joao |
| AÇAÍ DO ZÉ × ZÉ DO AÇAÍ | colide | C1 núcleo idêntico | ze × ze |
| AÇAÍ BRASIL × AÇAÍ PRIME | não colide | descartado (C4) | acai brasil × acai prime |
| PIZZARIA DO ZÉ × PIZZARIA BELLA NAPOLI | não colide | MÉDIA (0,75) | ze × bela napoli |
| PIZZARIA BELLA NAPOLI × BELLA NAPOLI PIZZAS | colide | ALTA (0,93) | bela napoli × bela napoli pizas |
| BARBEARIA DO JOÃO × BARBEARIA DO PEDRO | não colide | MÉDIA (0,76) | joao × pedro |
| BARBEARIA VIKING × VIKING BARBER SHOP | colide | ALTA (0,92) | viking × viking barber |
| MEGA AÇAÍ × MEGA PIZZA | não colide | ALTA (0,83) | mega acai × mega piza |
| KING AÇAÍ × AÇAÍ KING | colide | ALTA (0,84) | king acai × acai king |
| CAFÉ DO PORTO × CAFÉ DO BRASIL | não colide | ALTA (0,83) | porto × cafe do brasil |

Leitura: 5 de 6 negativos viram alerta. O C0 frequentemente **acerta o núcleo distintivo** (ze × joao, joao × pedro), mas o score da C4 não usa a dissimilaridade dos núcleos como veto — a semelhança do nome completo (inflada pelo termo comum) e a afinidade alta dominam. Falhas de C0: AÇAÍ e PIZZA não são reconhecidos como termo do produto (núcleo "mega acai", "acai brasil"); "CAFÉ DO BRASIL" gera núcleo inconsistente com "CAFÉ DO PORTO".

## 4. Verificações das citações (amostragem)

Conferidas palavra por palavra no texto do Manual de Marcas baixado de manualdemarcas.inpi.gov.br (versão de 24/11/2026), item 5.11:
- Regra inversa: "Como regra geral, quanto menor a semelhança entre os sinais, maior deverá ser a afinidade mercadológica (...)" — **confirmado**.
- Desgaste do signo = "a frequência com que determinados termos, elementos de composição ou elementos gráficos aparecem em marcas registradas de terceiros no segmento mercadológico em questão" — **confirmado**. Isto valida juridicamente a proposta de IDF/frequência calculado sobre o registro de marcas **por segmento** (e não sobre Nice).
- Com elemento desgastado, "o risco de conflito entre os signos só ficará caracterizado no caso de reprodução ou imitação capaz de gerar impressão de conjunto gráfica, fonética ou ideologicamente semelhante" — **confirmado**.
- Exemplos BRASIL TELECOM × OI TELECOM (deferimento), MAX BRASIL × MAXXI BRAZIL (colidentes apesar de MAX desgastado), CLÍNICA ORTOPÉDICA DO RIO DE JANEIRO × HOSPITAL DAS CLÍNICAS DO RIO DE JANEIRO (não colidem), PLANTUR × TURPLAN (não colidem) — **confirmados**.

## 5. Nuance que o relatório deve preservar

O termo comum **não é simplesmente apagado**: o INPI compara o conjunto, pesando elemento principal, distintividade e desgaste. Quando o termo fraco é o próprio elemento principal (CASA DO QUEIJO, PEIXE) ou os conjuntos inteiros se parecem (MAX BRASIL × MAXXI BRAZIL), há colidência. A regra algorítmica deve ser: "se tudo o que coincide é fraco, julgar pela semelhança do restante e do conjunto", nunca "remover o termo e esquecer".

## 6. Correção sobre afinidade (afinidade_especificacoes.md)

A base de similaridade da EUIPO **não** pode ser usada como tabela pronta: sem download em massa, sem API de similaridade, e os termos de uso proíbem extração substancial. Serve para consulta pontual/amostras. Fontes mais viáveis para a tabela de afinidade: JPO Similar Group Codes (download falhou com 403 — pendente), matriz da tese Maske (INPI 2024, 113.395 conflitos), lista de classes coordenadas USPTO, CNAE do CNPJ aberto, e as regras codificáveis das diretrizes EUIPO/CP15.

## 7. Contradição resolvida: apostilas (termos_uso_comum.md × repositorios_estudos.md)

Uma nota diz que o INPI parou de escrever apostilas caso a caso em 23/02/2016; a outra encontrou 218 apostilas na RPI 2920 (22/12/2026). Verificado pelo coordenador no XML `RM2920.xml` (38.143 processos): **todas as 218 apostilas estão no despacho IPAS270 ("Deferimento da petição") e pertencem a registros antigos, depositados entre 1956 e 2013**. As duas notas estão corretas: não há apostilas novas desde 2016, mas a RPI republica semanalmente as apostilas de registros antigos quando há petição neles. Consequência prática: dá para colher, de cada RPI, uma lista contínua de termos declarados não distintivos pelo próprio INPI (ex.: "SEM DIREITO AO USO EXCLUSIVO DA PALAVRA 'FASHION'", "'ALIMENTOS'", "'SITE'", "'FINCA'"); parte das apostilas é genérica ("DOS ELEMENTOS NOMINATIVOS") e não aponta termo — precisa de filtro.

## 8. Contexto do pipeline atual (para a comparação no relatório)

C0 normalização/núcleo (listas manuais: ~100 ELEMENTOS_DESGASTADOS, ~240 COMPLEMENTOS_DESCRITIVOS) → C1 nome/núcleo idêntico (hash) → C2 blocking fonético (5+2 índices; crédito de 0,62 para token desgastado compartilhado, com peso IDF) → C3 afinidade (tabela item×item Nice ~9,2k itens com correlatos, tabela classe×classe top-k, TF-IDF de especificações como fallback do modelo de embeddings) → C4 score SAW com pesos fixos (afinidade 0,357; núcleo 0,282; tipo 0,143; fonética 0,079; bônus 0,071; nome 0,067) e portões (regra inversa 2D, desgastado, núcleos genéricos) → C5 LLM (prompt com critério "único elemento comum desgastado → NENHUMA"), triagem priorizando a banda BAIXA/VIGIAR. Relatório agrupa alertas fracos por termo desgastado.
