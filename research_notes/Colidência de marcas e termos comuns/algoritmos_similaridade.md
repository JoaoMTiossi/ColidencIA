# Algoritmos e sistemas de detecção automatizada de colidência entre marcas nominativas: estado da arte e o que se aplica ao português brasileiro

> Escopo: marcas nominativas (word marks). Imagem só de passagem. Distintividade e fraqueza de termos comuns (IDF, crowded field, descritividade) ficam com outro pesquisador e aparecem aqui só quando fazem parte da descrição de algum sistema.
> Datas: priorizei fontes de 2015 a 2026. Os clássicos anteriores a 2015 vêm marcados como **[clássico]**.
> Data desta nota: dez/2026.

---

## 1. Similaridade fonética: que algoritmos funcionam para o português e qual a evidência de acurácia?

### Takeaway
Para o PT-BR, a evidência quantitativa é escassa e quase toda vem de domínios vizinhos (nomes de pessoa, logradouros, nomes de medicamentos), não de marcas. Nesses estudos, chaves fonéticas adaptadas (Metaphone-PTBR, BuscaBR) servem bem como **blocking/recall**, mas perdem para medidas de padrão (edit distance, n-gram) quando usadas sozinhas para pontuar. A melhor evidência disponível, em inglês e com nomes de medicamentos, mostra que uma **medida fonética baseada em traços articulatórios (ALINE, sobre transcrição fonética)** combinada com medidas ortográficas supera qualquer medida isolada.

### Cited Findings
- **Metaphone-PTBR** (Jordão & Rosa, 2012) é uma adaptação do Metaphone ao português do Brasil. Segundo o capítulo na LNCS, melhorou "consideravelmente" as consultas em campos de nome e endereço. — [Springer, Jordão & Rosa 2012](https://link.springer.com/chapter/10.1007/978-3-642-28601-8_25)
- O repositório do autor descreve o Metaphone-PTBR como transformação por regras fonéticas, com convenções próprias para LH, NH e R, porque o Metaphone original "não funciona bem para o português". Há ports em C, Python, PostgreSQL, PHP e Node. — [GitHub carlosjordao/metaphone-ptbr](https://github.com/carlosjordao/metaphone-ptbr); [GitHub bipbop/metaphone-ptbr](https://github.com/bipbop/metaphone-ptbr)
- **Comparação recente de 7 algoritmos fonéticos do Elasticsearch 7.3** (TCC, sem data explícita; rodapé © 2026). Foram 835 consultas sobre 853 logradouros históricos de São Paulo (Pauliceia 2.0), divididas em três faixas. No NDCG@5 da faixa "mudança mecânica de grafia" (ph→f, th→t, ll→l), os controles sem fonética ficam em 0,5807. Os fonéticos marcam: Soundex 0,9580, Double Metaphone 0,9570, Caverphone 0,9559, metaphone_ptbr 0,9541, Cologne 0,9507, Beider-Morse 0,8883 e Metaphone original 0,7989. Na faixa "variação lexical": Soundex 0,9511, Caverphone 0,9459, Cologne 0,9440, metaphone_ptbr 0,9383, Double Metaphone 0,9282, Beider-Morse 0,9265, Metaphone 0,9206 e ASCII-folding 0,8158. O metaphone_ptbr lidera as métricas sensíveis à posição no agregado porque gera **menos colisões** na faixa sem alteração (0,9967). Os ICs de 95% das diferenças entre os 4 ou 5 melhores incluem zero, ou seja, sem diferença estatisticamente significativa. — [GitHub caiopeternela/tcc](https://github.com/caiopeternela/tcc)
- Ruberto & Antoniazzi (ERBD 2017) compararam Soundex, Metaphone e Levenshtein adaptados ao PT-BR. O snippet do buscador atribui à função br_metaphone "a melhor média entre precisão e revocação", mas o texto acessível tinha só o resumo, então **não verifiquei no texto completo**. — [SBC/ERBD 2017](https://sol.sbc.org.br/index.php/erbd/article/download/3035/2997/)
- Os slides PGBR2015 dos mesmos autores relatam 99,1% de precisão para uma função de busca fonética, com a ressalva de que ela funciona melhor com palavras de dicionário. Para marcas, que muitas vezes são neologismos, isso pesa. — [SlideShare PGBR2015](https://pt.slideshare.net/DiogoLVGRubert/o-uso-de-funes-de-similaridade-e-distncia-entre-strings-adaptadas-ao-portugus-brasileiro)
- **BuscaBR**: algoritmo de chave fonética brasileiro baseado no Metaphone, criado em Delphi. A gem Ruby `fonetica` o implementa. Exemplo: "wagner batista" e "vagner baptista" geram a mesma chave, "VM BT". Não encontrei avaliação quantitativa publicada do BuscaBR. — [rubydoc fonetica](https://rubydoc.info/gems/fonetica/file/README.textile); [GitHub HudsonAfonso/fonetica](https://github.com/HudsonAfonso/fonetica); [Monografia FAGOC](https://www.firebase.com.br/imgdocs/soundex.pdf)
- Limitação prática de chaves fonéticas em pareamento de grandes bases brasileiras (IPEA): "Alex" e "Aleks" geram códigos diferentes, e palavras distintas podem gerar a mesma chave, o que aumenta o número de pares a comparar. Fonte vista só via snippet; o PDF exigiu autenticação. — [IPEA](https://repositorio.ipea.gov.br/server/api/core/bitstreams/ddf0dc73-96e0-4d54-be0f-7bb5ec660af9/content)
- **[clássico] Kondrak & Dorr (COLING 2004; AIIM 2006)** sobre nomes de medicamentos confundíveis (look-alike/sound-alike):
  - O **ALINE** pontua pares de palavras transcritas foneticamente decompondo fonemas em cerca de uma dúzia de traços (Place, Manner, Voice…) com pesos de saliência. O alinhamento é feito por programação dinâmica, com penalidade de indel, penalidade para vogais e normalização pelo comprimento.
  - Na base só de sound-alike, ALINE e EDITEX foram as melhores medidas individuais.
  - O **COMBINED** (média simples de PREFIX, EDIT, BI-SIM e ALINE) teve recall@10 de 0,6462 e recall@20 de 0,7737 nessa base (83 nomes contra 2.596 candidatos).
  - Mesmo com transcrição "aproximada por ~30 regras regex", o ALINE ajudou, e os autores dizem que uma transcrição mais sofisticada provavelmente melhoraria o resultado.
  - Transcrever para fonética antes de aplicar medidas ortográficas também melhorou levemente o recall delas.
  - Fonte: [ACL Anthology C04-1137](https://aclanthology.org/C04-1137.pdf)
- O sistema de Kondrak foi a base do sistema da FDA (desenvolvido pela Project Performance Corp.) para detectar nomes de medicamentos confundíveis. — [Kondrak, resumo AIIM 2006](https://webdocs.cs.ualberta.ca/~kondrak/abstracts/absAIIM.html); [EurekAlert](https://www.eurekalert.org/news-releases/777525)
- O POCA da FDA combina escores fonético e ortográfico e classifica os pares em faixas: alta similaridade (≥70%), moderada (50–69%) e baixa (≤49%). — [PMC7238771](https://pmc.ncbi.nlm.nih.gov/articles/PMC7238771)
- **[clássico] Christen (2006)**, nomes de pessoa em 4 bases reais e 123 testes por base:
  - "Pattern matching methods clearly outperform phonetic encoding methods".
  - "Simple phonetic encoding methods perform better than more complex ones".
  - "Combined techniques do not perform as good as expected" (Editex e **syllable alignment distance**).
  - "No technique performs better than all others".
  - Fonte: [Christen, slides 2006](http://users.cecs.anu.edu.au/~Peter.Christen/publications/mcd2006-slides.pdf)
- **Marcas, fonética + CNN (Ko et al., 2018, arXiv)**: features fonéticas 2-gram em formato 2D para uma CNN, treinadas com 12.553 pares foneticamente similares e 34.020 não similares (2010–2016). Acurácia de julgamento de cerca de 92%. A página não diz a origem dos rótulos nem o idioma; os autores têm nomes coreanos, o que sugere KIPO, mas não confirmei. — [arXiv 1802.03581](https://arxiv.org/abs/1802.03581)
- **Marcas, fonética (Anuar, Setchi & Lai, IEEE SMC 2014)**: o método combina similaridade de strings baseada em fonologia com "typography mapping" e "token rearrangement" (reordenação de tokens). — [Semantic Scholar](https://www.semanticscholar.org/paper/Trademark-retrieval-based-on-phonetic-similarity-Anuar-Setchi/0c180e44c0a08e6e6a8820f05c7e513a0c7493b4); DOI 10.1109/smc.2014.6974151
- **Transcrição G2P para IPA em PT-BR, insumo para ALINE e distância por traços**:
  - O modelo BIPA (ByT5-small, PROPOR 2026) relata PER mínimo de 2,66% na validação; a versão preview do paper dá 3,6%, então há divergência entre versões. O model card avisa que dialetos do Nordeste e do Centro-Oeste estão sub-representados. — [ACL Anthology 2026.propor-1.47](https://aclanthology.org/2026.propor-1.47/); [Hugging Face BIPA](https://huggingface.co/thiagomonteles/BIPA_g2p_Multidialect_Byt5)
  - Há alternativas: xphoneBR (Transformer) e um modelo multilíngue com PER médio de 3,5% no ipa-dict, mas não específico de PT. — [xphoneBR](https://github.com/traderpedroso/xphoneBR/blob/main/README.md); [arXiv 2509.03300](https://arxiv.org/pdf/2509.03300v1)

### Inferences
- Para o ColidencIA, as evidências apoiam usar chaves fonéticas (metaphone-ptbr, BuscaBR ou regras próprias) **só como blocking**. Vale gerar **várias chaves por marca** e unir os candidatos: o recall sobe sem custo grande, e a colisão excessiva vira problema de ranking, não de recall. Para a pontuação, usar uma distância contínua sobre a transcrição fonética: edit distance ponderada por traços, ALINE-like, ou Levenshtein sobre IPA.
- Um caminho barato e bem fundamentado é transcrever cada marca para IPA com um G2P PT-BR (regras ou ByT5) e calcular uma distância por traços articulatórios, como o ALINE. Kondrak obteve ganho mesmo com transcrição grosseira. Atenção: marcas estrangeiras pronunciadas "à brasileira" (ex.: "Nike" ↔ "naiki") exigem G2P ciente de anglicismos ou múltiplas pronúncias candidatas.
- As diferenças entre algoritmos fonéticos no estudo de logradouros não são significativas. Portanto, a escolha entre metaphone-ptbr, Soundex e Double Metaphone tende a importar menos do que **combinar fonético e ortográfico** e calibrar com dados de marcas.

### Gaps
- Não encontrei **nenhum estudo publicado que avalie algoritmos fonéticos em marcas brasileiras** (decisões do INPI) com precisão/recall.
- Não encontrei avaliação quantitativa do BuscaBR nem um paper original com autoria clara.
- Não encontrei ALINE nem distância por traços aplicada ao PT-BR para nomes ou marcas.
- Não consegui ler o texto completo de Anuar (SMC 2014) nem a tese de 2015; o servidor de Cardiff retornou 403. Os resultados numéricos ficam sem verificação.
- Não verifiquei o número de 2,66% do BIPA contra o 3,6% da versão preview.

---

## 2. Similaridade ortográfica e visual de strings: edit distance, n-gram, LCS, peso do início da palavra e confundibilidade

### Takeaway
Nenhuma medida isolada vence. O resultado mais replicado, em nomes de medicamentos e de pessoas, é que **combinar medidas complementares** (prefixo, edit distance, bigram com restrição de ordem como BI-SIM, e fonética) supera cada componente. Também há evidência empírica forte de que o **início da palavra importa**: 74,2% dos pares confundíveis de medicamentos compartilham o segmento inicial.

### Cited Findings
- **[clássico] Kondrak & Dorr (2004)** sobre o gold set USP (582 nomes, 169.071 pares, 399 pares confundíveis):
  - 74,2% dos pares confundíveis têm segmento inicial idêntico, o que justifica dar mais peso ao início.
  - O **BI-SIM** é um LCS sobre bigramas com similaridade graduada, um segmento de padding no início (para aumentar o peso da letra inicial) e normalização pelo comprimento maior. Ele superou BIGRAM, TRIGRAM, LCSR, EDIT, NED, Soundex e Editex.
  - O **COMBINED** (média de PREFIX, EDIT, BI-SIM e ALINE) atingiu recall@10 de 0,8560 e recall@20 de 0,9137, e o recall médio passa de 90% com só os 15 melhores candidatos.
  - Críticas ao Dice de bigramas: retorna 0 em Verelan/Virilon, dá 1,0 em Xanex/Nexan e subpondera o segmento inicial.
  - LCSR falha quando há pouca sobreposição literal mesmo com som parecido (Luride/Lortab).
  - O n-gram acerta substrings longas (Chlorpromazine/Prochlorperazine), mas erra sound-alikes com poucos bigramas comuns (Nasarel/Nizoral).
  - Os autores sugerem refinar a escala de similaridade entre n-gramas com frequências de confusão **tipográfica ou cursiva** (ex.: en/im).
  - Fonte: [ACL Anthology C04-1137](https://aclanthology.org/C04-1137.pdf)
- **Jaro-Winkler**: o ajuste de Winkler aumenta o escore quando os primeiros caracteres coincidem (até 4). Num estudo de pareamento clínico, com limiar 0,8 o JW teve as maiores sensibilidades de pareamento (97,4% e 97,7%). O domínio é outro, então isso é só evidência de apoio. — [Christen 2006, repositório ANU](https://researchportalplus.anu.edu.au/en/publications/a-comparison-of-personal-name-matching-techniques-and-practical-i/); [NLM LHNCBC](https://lhncbc.nlm.nih.gov/LHC-publications/pubs/Realworldperformanceofapproximatestringcomparatorsforuseinpatientmatching.html)
- **[clássico] Christen (2006)**: "even small changes of the threshold can result in dramatic drops in matching quality". Codificações fonéticas são muito mais rápidas que medidas de padrão. Skip-grams e técnicas híbridas decepcionaram. — [Christen, slides](http://users.cecs.anu.edu.au/~Peter.Christen/publications/mcd2006-slides.pdf); [ANU](https://researchportalplus.anu.edu.au/en/publications/a-comparison-of-personal-name-matching-techniques-and-practical-i/)
- Na comparação de buscadores de marcas (Katyal & Kesari, dados de 2019–2020), as métricas exploratórias foram nº de resultados, nº de matches exatos, nº de matches fonéticos (via Soundex) e nº de matches "próximos" por substituição de letras. Na Trademarkia, cerca de 40% dos resultados batiam foneticamente; na TrademarkNow, cerca de 50%. — [arXiv 2601.17072 (repost de BTLJ vol. 35, 2020)](https://arxiv.org/pdf/2601.17072)
- O WIPO Global Brand Database oferece modo "fuzzy", que retorna nomes com algumas letras diferentes, em qualquer ordem, só em alfabeto latino e excluindo matches exatos. Exemplo para "Foam": Fiam, Faam, Foma, Mao, Flam. O GBD e o TMview permitem ajustar o "fuzzy factor". — [WIPO GBD doc](https://branddb.wipo.int/assets/gbd_doc.pdf) (conteúdo visto via snippet); [IPKat 2017](https://ipkitten.blogspot.com/2017/08/battle-of-free-trade-mark-databases.html?hl=en)
- Anuar et al. usam "typography mapping", isto é, mapear confusões tipográficas, como componente da similaridade em marcas. — [Semantic Scholar, Anuar et al. 2014](https://www.semanticscholar.org/paper/Trademark-retrieval-based-on-phonetic-similarity-Anuar-Setchi/0c180e44c0a08e6e6a8820f05c7e513a0c7493b4)

### Inferences
- Para o ColidencIA, vale montar um **vetor de features** com várias medidas, em vez de um escore único:
  - prefixo comum normalizado;
  - Jaro-Winkler;
  - Levenshtein normalizado e Damerau;
  - BI-SIM ou LCS de bigramas;
  - Jaccard de trigramas com padding;
  - distância fonética sobre IPA;
  - igualdade de chaves fonéticas.

  Os pesos devem ser aprendidos (ver seção 4) a partir de decisões reais. A média simples de Kondrak já é uma linha de base forte e fácil de replicar.
- Confundibilidade visual (rn↔m, l↔I, 0↔O, c↔e) e por teclado tem fundamentação conceitual (Kondrak sugere frequências de confusão; Anuar usa typography mapping), mas **não encontrei evidência quantitativa do ganho em marcas**. É uma feature barata, mas de prioridade secundária.
- Como os limiares são frágeis (Christen), limiares fixos por medida tendem a ser piores que um modelo único calibrado sobre todas as features.

### Gaps
- Não encontrei estudo que compare diretamente Levenshtein, Jaro-Winkler, n-gram e LCS **em pares de marcas rotulados** com métricas publicadas, nem em PT-BR nem em outra língua.
- Não encontrei evidência quantitativa sobre matrizes de confusão de teclado ou visuais aplicadas a marcas.

---

## 3. Similaridade conceitual e semântica: traduções, sinônimos, embeddings multilíngues, WordNet e LLMs

### Takeaway
A similaridade conceitual é o aspecto **menos maduro** na literatura de marcas. Os trabalhos acadêmicos (Cardiff, 2013–2016) usam recursos léxicos tipo WordNet. Os sistemas oficiais divulgados usam embeddings, mas para **produtos e serviços**, não para o sinal. Não encontrei nenhum sistema documentado que detecte automaticamente equivalentes estrangeiros (KING × REI) com avaliação publicada.

### Cited Findings
- Anuar, Setchi & Lai (Procedia CS 22, 2013) propõem modelo de recuperação de marcas por similaridade conceitual com PLN e tecnologia semântica, e afirmam que a similaridade conceitual era uma área "never previously studied" em recuperação de informação. — [ResearchGate](https://www.researchgate.net/publication/270980247_A_Conceptual_Model_of_Trademark_Retrieval_based_on_Conceptual_Similarity)
- Setchi & Anuar (Expert Systems with Applications, 2016) combinam similaridade visual, semântica e fonética num escore agregado por **motor fuzzy**. A avaliação usou medidas de RI e julgamento humano. Não consegui acessar os números. — [ORCA Cardiff (manuscrito aceito)](https://orca.cardiff.ac.uk/93588/7/Setchi%20Anuar%20ESWA.pdf)
- A recuperação semântica de marcas de Anuar, Setchi & Lai (IEEE, 2016) foi validada numa base de **1.400 casos litigados** e 378.943 nomes de empresas (via snippet). — [ORCA Cardiff](https://orca.cardiff.ac.uk/73641/1/SETCHI%20-%20Semantic%20retrieval%20of%20Trademarks.pdf)
- Liu, Li, Sun & Si (Alibaba, SIGIR 2021) propõem um modelo que integra informação semântica, fonética e visual para detectar marcas similares, provavelmente marcas chinesas. Não consegui os resultados; o ACM retornou 403. — [DOI 10.1145/3404835.3463038](https://doi.org/10.1145/3404835.3463038); [dblp](https://dblp.uni-trier.de/rec/conf/sigir/LiuLSS21.html)
- Na doutrina, a equivalência de significado entre línguas é critério real:
  - No TMEP (EUA), "In re American Safety Razor" considerou BUENOS DIAS similar a GOOD MORNING.
  - Na China (CNIPA), marca estrangeira e marca chinesa com mesmo significado são similares, mas a mera semelhança sonora entre línguas não basta (ex.: 福达 × FUDA).
  - Fonte: blog de escritório de advocacia, qualidade média. — [Harris Sliwoski](https://harris-sliwoski.com/?p=123646)
- Embeddings cross-lingual colocam palavras equivalentes de línguas diferentes próximas no espaço vetorial. Mas os benchmarks cross-lingual de similaridade herdam os problemas dos monolíngues: confusão entre **similaridade e relação** (relatedness) e polissemia não tratada. — [Ruder et al., survey arXiv 1706.04902](https://arxiv.org/pdf/1706.04902)
- O UK IPO, no "Check if you could register your trade mark" (registro ATRS de 16/12/2025), usa **FastText 300-d** com banco vetorial só para mapear a descrição de produtos e serviços do usuário a termos pré-aprovados. Para o texto da marca, usa "manually defined rules for approximate matching". — [GOV.UK ATRS](https://www.gov.uk/algorithmic-transparency-records/ipo-check-if-you-could-register-your-trade-mark-tool)
- Um TCC do IFPI (2023) aplicou Word2Vec, FastText e BERT (bert-base-nli-mean-tokens) com similaridade de cosseno e limiar 0,6 a **304 marcas indeferidas** pelo INPI por colidência. Resultados: BERT 86,51% de "acurácia" e F1 92,77%, FastText 84,21%, Word2Vec 73,36%, todos com recall de 100%. **Ressalva metodológica forte**: a base só tinha casos positivos (indeferidos), então recall de 100% é trivial ("nenhum caso teve similaridade igual a zero") e a "precisão" não mede falsos positivos reais. — [IFPI TCC 2023](https://bia.ifpi.edu.br/jspui/bitstream/123456789/3060/4/2023_tcc_mmtorres.pdf)
- Uma patente dos EUA intitulada "Artificial intelligence system for translation-less similarity analysis in multi-language contexts" propõe embeddings agnósticos à língua. Vi só o título e a figura, não as reivindicações. — [USPTO 11797530](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11797530)

### Inferences
- Para KING × REI, ROI × REI e similares, o ColidencIA pode combinar três camadas:
  1. dicionário bilíngue/multilíngue e OpenWordNet-PT para tokens que sejam palavras de dicionário;
  2. embeddings multilíngues de sentença ou palavra (família LaBSE/E5) para gerar candidatos conceituais via ANN;
  3. LLM para confirmar a equivalência só nos candidatos.

  A ressalva sobre similaridade × relação é crítica. "CAFÉ" e "XÍCARA" estão próximos em embeddings, mas não são conceitualmente idênticos para fins marcários. Por isso o LLM ou regras devem decidir, e o embedding só deve propor.
- O caso do IFPI mostra o risco de avaliar embeddings genéricos sem negativos. Qualquer experimento conceitual no ColidencIA precisa de pares negativos difíceis (mesma classe, sem colidência).

### Gaps
- Não encontrei avaliação publicada de embeddings multilíngues ou LLMs para **equivalência conceitual entre marcas** (ex.: tradução), nem dataset com pares conceituais rotulados.
- Não verifiquei métricas do OpenWordNet-PT (cobertura, nº de synsets) nesta rodada.
- Não consegui acessar os números de Setchi & Anuar (2016) nem de Liu et al. (2021).

---

## 4. Desenho do sistema: blocking e geração de candidatos, scoring e agregação, marcas com várias palavras

### Takeaway
Os sistemas que divulgam alguma coisa seguem o mesmo padrão:
- **geração de candidatos ampla** (regras, chaves fonéticas, fuzzy, vetores);
- **ranking** aprendido a partir de decisões humanas históricas (seleções de analistas, decisões de examinadores e tribunais);
- **revisão humana** no topo do ranking.

Na literatura de entity resolution, blocking e string similarity joins ainda superam busca por vizinho mais próximo como forma de reduzir o espaço de busca. Para marcas com várias palavras, quase não há evidência algorítmica publicada.

### Cited Findings
- **CompuMark / Clarivate, Trademark Watch Analyzer** (página sem data; o FAQ diz "still in development, but with the core functionalities ready"):
  - "Watch Matching Algorithm" com "rules-based algorithm (3k+)" mais uma rede neural treinada em seleções históricas.
  - "Trademark Name Ranking", um ranking de similaridade verbal "trained on 5 years of trademark selections" feitas por analistas internos em buscas completas anteriores.
  - "Opposition Strength", um escore de IA (Darts-ip) treinado em decisões de juízes e examinadores, que considera similaridade dos termos, jurisdição e produtos e serviços.
  - Ranking de produtos e serviços por "frequent pairings and contextual relevance".
  - Processa "154k watch hits" por dia, revisados por especialistas.
  - Fonte: [Clarivate](https://clarivate.com/intellectual-property/compumark/trademark-watch-analyzer/)
- **TrademarkNow (ex-Onomatics)**: o modelo deriva (sem se basear diretamente) do protótipo de lógica fuzzy MOSONG, de Anna Ronkainen, criado para modelar vagueza no raciocínio jurídico. Segundo a entrevista de 2017, a IA usa a métrica de similaridade para **ordenar resultados de busca e de vigilância por relevância**, e não para decidir casos. Segundo Katyal & Kesari, o algoritmo "incorpora o papel de produtos e serviços" no cálculo. — [Artificial Lawyer 2017](https://www.artificiallawyer.com/2017/06/19/anna-ronkainen-trademarknow-ai-is-at-our-core/); [Slides Ronkainen](https://es.slideshare.net/ronkaine/trademarknow-and-its-research-background); [arXiv 2601.17072](https://arxiv.org/pdf/2601.17072)
- **TradeMarker** (Mosseri, Rusanovsky & Oren, HCII 2019) faz **buscas independentes por aspecto** (similaridade automática de conteúdo, imagem/pixel, texto e conteúdo manual) em vez de um único escore combinado. Num resumo de terceiros, sem os aspectos automáticos só cerca de 30% dos pares de teste tinham o par esperado entre os 200 primeiros resultados; o número não foi verificado no original. — [Springer](https://link.springer.com/chapter/10.1007/978-3-030-23525-3_13); [ResearchGate](https://www.researchgate.net/publication/334352698_TradeMarker_-_Artificial_Intelligence_Based_Trademarks_Similarity_Search_Engine)
- **UK IPO (ATRS, 12/2025)**:
  - texto da marca com regras manuais de matching aproximado;
  - produtos e serviços com FastText e banco vetorial;
  - imagem com ViT-B-16-SigLIP e banco vetorial;
  - ~3 milhões de marcas (1,1 milhão de imagens), split 80/20;
  - ground truth: "earlier marks" citadas por examinadores;
  - métrica Hit Rate@N (HR@5, HR@50), sem valores publicados;
  - engenheiros revisam estatísticas mensais e retreinam se o desempenho cair.

  Fonte: [GOV.UK ATRS](https://www.gov.uk/algorithmic-transparency-records/ipo-check-if-you-could-register-your-trade-mark-tool)
- **Entity resolution, blocking × vizinho mais próximo**: o primeiro estudo experimental sistemático (Papadakis et al., 2022) comparou workflows de blocking, string similarity joins e métodos de vizinho mais próximo (vetorização de perfis) em 10 bases reais. Concluiu pela "superiority of blocking workflows and string similarity joins". — [arXiv 2202.12521](https://arxiv.org/abs/2202.12521)
- O survey de referência sobre blocking e filtering para ER (Papadakis, Skoutas, Thanos & Palpanas, ACM CSUR 53(2), 2020) parte da complexidade quadrática inerente da ER e cobre métodos híbridos e paralelização. — [arXiv 1905.06167](https://arxiv.org/abs/1905.06167)
- **Agregação**:
  - Kondrak: a média simples de 4 medidas venceu cada uma isoladamente, e "a linear combination of several measures… is likely to outperform any individual measure". — [ACL C04-1137](https://aclanthology.org/C04-1137.pdf)
  - Cardiff: agregação por motor fuzzy. — [ORCA](https://orca.cardiff.ac.uk/93588/7/Setchi%20Anuar%20ESWA.pdf)
  - CompuMark: rede neural mais regras. — [Clarivate](https://clarivate.com/intellectual-property/compumark/trademark-watch-analyzer/)
  - Em mediação de disputas, Spyratos et al. (arXiv, dez/2026) usaram árvores de decisão e redes neurais sobre similaridade textual da denominação, da imagem e dos produtos e serviços. Identificaram casos de baixo risco com 81% de acurácia (mediação) e 93% (conciliação), e observaram que o baixo risco de conflito ocorre numa faixa de similaridade "similar mas não idêntica". — [arXiv 2612.05852](https://arxiv.org/abs/2612.05852)
- **Marcas com várias palavras**:
  - O teste europeu exige "global appreciation… based on the overall impression…, bearing in mind… their **distinctive and dominant components**" (SABEL v Puma, citado por Vandamme et al.). — [ICAIL 2023](https://orbi.uliege.be/bitstream/2268/322890/1/ICAIL2023.pdf)
  - Katyal & Kesari: em "multi-word or slogan marks", os humanos "are likely to be the best at determining areas of particular strength". — [arXiv 2601.17072](https://arxiv.org/pdf/2601.17072)
  - Anuar et al. incluem "token rearrangement" na similaridade fonética. — [Semantic Scholar](https://www.semanticscholar.org/paper/Trademark-retrieval-based-on-phonetic-similarity-Anuar-Setchi/0c180e44c0a08e6e6a8820f05c7e513a0c7493b4)
- Produtos e serviços como fator aprendido: um trabalho publicado na World Patent Information (vol. 85, jun/2026) usa 107.570 registros da EUIPO (2012–2024) sobre pares de produtos e serviços para prever as decisões de similaridade do escritório. Combina embeddings de transformer ajustados com features categóricas. Visto só via snippet e catálogo; o ScienceDirect retornou 403. — [WIPO TIND](https://tind.wipo.int/record/60334?ln=en); [ScienceDirect](https://www.sciencedirect.com/science/article/pii/S017221902600027X)
- Também em produtos e serviços: Shmatkov et al. (COLINS 2023) compararam count vectorizer, TF-IDF, word2vec e doc2vec com cosseno ou Tanimoto, e propuseram um greedy matching de conjuntos de termos que pode considerar a diferença de tamanho dos conjuntos. — [CEUR Vol-3403](https://ceur-ws.org/Vol-3403/paper24.pdf)

### Inferences
- A cascata do ColidencIA (normalização → núcleo idêntico → blocking fonético → afinidade → escore com gates → LLM) está alinhada ao padrão da indústria. A diferença dos líderes (CompuMark e TrademarkNow) é **aprender o ranking a partir das decisões dos próprios analistas**. A recomendação mais concreta é registrar cada decisão do analista (alerta aceito ou descartado, motivo) e treinar periodicamente um ranker: gradient boosting ou regressão logística sobre as features das seções 1–3, mais afinidade de classe e especificação, mais a dominância do token. Esse ranker substituiria ou recalibraria os pesos manuais.
- Para blocking com 47k × 19k (~893 milhões de pares por RPI), as evidências de ER favorecem índices invertidos sobre várias chaves (chave fonética, prefixo, trigramas, núcleo após remover termos genéricos) mais similarity joins. ANN vetorial ficaria como canal **complementar**, sobretudo para o conceitual (seção 3), e não como substituto.
- Para marcas com várias palavras, a lacuna sugere implementar alinhamento de tokens (melhor par token a token, estilo Monge-Elkan ou atribuição húngara), com peso do token dominante ou distintivo. A medição da distintividade fica com o outro pesquisador. Também ajuda gerar features separadas: "similaridade do melhor token", "similaridade da string inteira" e "cobertura".

### Gaps
- Nenhum fornecedor divulga features, pesos, limiares ou métricas do ranker.
- Não encontrei avaliação publicada de alinhamento de tokens ou dominant element weighting em marcas.
- Não verifiquei o texto completo da WPI 2026 nem os resultados do TradeMarker.

---

## 5. Literatura acadêmica: datasets, métricas e resultados

### Takeaway
A literatura quantitativa sobre marcas nominativas é pequena e fragmentada. Os desenhos de avaliação mais úteis para benchmark usam **decisões jurídicas reais como ground truth**: recusas 2(d) nos EUA, oposições na EUIPO, "earlier marks" citadas por examinadores no Reino Unido. As métricas mais comuns são **recall@k / hit rate@k, match ratio e rank do par conhecido**. Os resultados variam muito, de recall 0,15 a 0,69 em buscadores comerciais até cerca de 92% de acurácia em classificação de pares fonéticos.

### Cited Findings
- **Katyal & Kesari (Berkeley Tech. L.J. 35:501, 2020; repost no arXiv 2601.17072)**:
  - Gold set: marcas recentemente **recusadas por 2(d)** (likelihood of confusion) na USPTO. Os autores recusaram, de propósito, gerar marcas sintéticas trocando letras porque isso "does not reflect the true data generating process".
  - Escala: ~100–115 marcas consultadas; dados coletados em 2019 e consultados entre 2019 e 2020.
  - Recall / precisão sem limite de resultados: TrademarkNow 0,691 / 0,063; Markify 0,610 / 0,0069; Corsearch 0,370 / 0,028; TESS (USPTO) 0,146 / 0,0065; Trademarkia 0,106 / 0,049.
  - "Most search engines fail to find a killer mark more often than not."
  - Na Markify e na TrademarkNow, bastaria parar nos 50 primeiros resultados; na Corsearch e na Trademarkia, perto de 100.
  - Volume para 115 marcas: Markify ~27.000 resultados, TESS e Trademarkia ~8.000, TrademarkNow ~3.000.
  - **Conflito de interesse**: o estudo teve apoio de uma bolsa da Markify, e os autores declaram liberdade total.
  - Fonte: [arXiv 2601.17072](https://arxiv.org/pdf/2601.17072); [BTLJ](https://btlj.org/data/articles2020/35_2/03-Katyal_WEB_04-03-21.pdf)
- **Ronkainen (ICAIL 2013)**: estudo de 30.000 conflitos na plataforma TrademarkNow (algoritmo Onomatics), com **precisão ~80% e recall ~94,9%**, segundo Katyal & Kesari. O número é do próprio fornecedor e de 2013. — [arXiv 2601.17072](https://arxiv.org/pdf/2601.17072); [Slides ICAIL 2013](https://es.slideshare.net/ronkaine/ronkainen-icail2013)
- **Vandamme, Cabay & Debeir (ICAIL 2023)**, só buscadores de imagem:
  - Ground truth: 8.126 decisões da Divisão de Oposição da EUIPO (23/03/2016 a 31/05/2022). A marca do requerente é usada como consulta, e mede-se se a marca do oponente aparece (**Match Ratio**) e em que posição (**Rank**).
  - Premissa: toda oposição implica algum grau de similaridade, independentemente do desfecho.
  - Resultados: EUIPO com match ratio ≥62,01%; BOIP com no máximo 11,72% e rank médio de 14,21 quando acha; diferença pequena conforme o desfecho de LoC.
  - Fonte: [ORBi ICAIL 2023](https://orbi.uliege.be/bitstream/2268/322890/1/ICAIL2023.pdf)
- **[clássico] Kondrak & Dorr (2004)**: avaliação por **recall@k macro-averaged por nome** contra gold set; os números estão nas seções 1 e 2. — [ACL C04-1137](https://aclanthology.org/C04-1137.pdf)
- **Ko et al. (2018)**: classificação binária de pares fonéticos com 46.573 pares e ~92% de acurácia. — [arXiv 1802.03581](https://arxiv.org/abs/1802.03581)
- **Bhambhoria, Liu et al. (arXiv 2201.01164, 2022)** fizeram fine-tuning do RoBERTa para prever likelihood of confusion a partir de jurisprudência de marcas. Liberaram um dataset curado de casos e preveem escores intermediários (os fatores) para apoiar a decisão final. Perdas: cross-entropy na decisão e Smooth L1 nos fatores. — [arXiv 2201.01164](https://arxiv.org/html/2201.01164v1)
- **Lim (Trademark Reporter 114(6), 2024)** analisou 188 casos de apelação sobre likelihood of confusion em 5 anos. A similaridade das marcas aparece em 85% dos casos. O autor defende que um algoritmo aplicaria os fatores com mais consistência que os juízes. — [TMR Lim 2024](https://www.inta.org/wp-content/uploads/public-files/resources/the-trademark-reporter/TMR-Vol-114-No-6-Lim.pdf)
- **Brasil**: o TCC do IFPI (2023, 304 casos indeferidos do INPI, só positivos) é a única avaliação com dados do INPI que encontrei; ver a ressalva na seção 3. — [IFPI](https://bia.ifpi.edu.br/jspui/bitstream/123456789/3060/4/2023_tcc_mmtorres.pdf)
- **Imagem, só de passagem**:
  - Trappey et al. (AEI 2021): CNN com triplet loss, Recall@10 ~95%. — [NYCU Scholar](https://scholar.nycu.edu.tw/zh/publications/an-intelligent-content-based-image-retrieval-methodology-using-tr/)
  - Há datasets grandes, como o METU, com mais de 923 mil imagens. — [MDPI Applied Sciences 2022](https://doi.org/10.3390/app12031752); [arXiv 1701.05766](https://arxiv.org/pdf/1701.05766)
  - Trappey et al. (AEI, ago/2020) também publicaram "Intelligent trademark similarity analysis of image, spelling, and phonetic features using machine learning methodologies", mas só confirmei o título.

### Inferences
- O desenho mais transferível para o INPI usa decisões reais como gold set, nos moldes de Vandamme (oposições) e Katyal (recusas):
  - **indeferimentos com base no art. 124, XIX, que citam a marca anterior**;
  - **oposições publicadas na RPI** (pares requerente × oponente);
  - decisões de nulidade e recurso.

  Para cada par, a pergunta é se o pipeline, rodando sobre a RPI daquela semana, teria gerado o alerta e em que posição.
- A precisão muito baixa dos buscadores comerciais (<0,07) mostra que o problema de negócio é **ranking com orçamento de revisão**, não classificação binária. As métricas principais do ColidencIA deveriam ser recall@k por marca do portfólio e recall dado um orçamento fixo de alertas por semana.

### Gaps
- Não existe, até onde achei, dataset público de pares de **marcas nominativas brasileiras** rotulados.
- Não verifiquei os números dos papers de Cardiff, do Liu et al. 2021 (SIGIR), do Trappey et al. 2020 nem do Bhambhoria et al. (F1).
- Não encontrei papers acadêmicos de "trademark conflict" com LLM e métricas (ver seção 7).

---

## 6. Sistemas comerciais e oficiais: o que divulgam sobre métodos e como controlam falsos positivos na vigilância

### Takeaway
Os escritórios oficiais divulgam **modos de busca** (exata, fuzzy, fonética, imagem), mas quase nunca os algoritmos. Os fornecedores divulgam a **arquitetura em alto nível**: regras, redes treinadas em seleções históricas de analistas e escores de força de oposição treinados em decisões. Nenhum publica taxas de falso positivo. O controle de ruído é feito por ranking, faixas de risco e revisão humana.

### Cited Findings
- **WIPO Global Brand Database**: busca fuzzy e fonética lançadas em 2011 como "novelty" da busca avançada; o fuzzy só funciona em alfabeto latino. — [WIPO 2011](https://www.wipo.int/pressroom/en/articles/2011/article_0007.html); [WIPO GBD doc](https://branddb.wipo.int/assets/gbd_doc.pdf)
- **TMview / eSearch plus (EUIPO)**: as fontes divergem. Um relatório do JPO diz que o TMview acha mecanicamente marcas de som parecido, enquanto o IPKat (2017) atribui o modo fonético ao GBD e o "fuzzy" ao TMview. Não consegui confirmar o algoritmo. — [JPO 114](https://www.jpo.go.jp/resources/report/sonota/service/document/h28-access/114.pdf); [IPKat 2017](https://ipkitten.blogspot.com/2017/08/battle-of-free-trade-mark-databases.html?hl=en)
- **EUIPO e BOIP, imagem**: ferramenta própria da EUIPO desde 29/11/2021; a BOIP licenciou a tecnologia de um fornecedor privado em out/2020. Os modelos não são públicos. — [ICAIL 2023](https://orbi.uliege.be/bitstream/2268/322890/1/ICAIL2023.pdf)
- **UK IPO**: regras manuais para o texto, FastText para produtos e serviços e SigLIP para imagem; a ferramenta é "indicative guidance only", e a decisão é humana. — [GOV.UK ATRS](https://www.gov.uk/algorithmic-transparency-records/ipo-check-if-you-could-register-your-trade-mark-tool)
- **INPI (Brasil)**: projeto P1.16 do Plano de Ação 2025, "Registro de Marcas com IA", com Sebrae e UFG.
  - Entregas: ferramenta de busca de anterioridades com IA para os examinadores e um formulário inteligente com busca nominativa, busca figurativa, avaliação de termos impeditivos e IA para classificar produtos e serviços.
  - Premissas do próprio INPI: "BuscaWeb é limitado para o usuário externo" e a busca do IPAS "é lenta e trabalhosa".
  - Os resultados preliminares (dez/2025) comparam velocidade e qualidade da busca nominativa com o sistema atual. Os percentuais nos gráficos (6/43/51% e 24/26/41/9%) não puderam ser mapeados às categorias com segurança na extração do PDF.
  - Cronograma: entrega final em dez/2026; testes e ajustes em fev/2027; próximos passos incluem "testes escalonados com examinadores" e nova infraestrutura com GPU.
  - Fonte: [INPI/DIRMA, dez/2025](https://www.gov.br/inpi/pt-br/central-de-conteudo/noticias/inpi-sebrae-e-ufg-apresentam-projeto-que-utiliza-ia-para-simplificar-registro-de-marcas/DIRMA_Ferramenta_IA_Dez_2025.pdf)
- **CompuMark (Clarivate)**: regras (3k+) mais rede neural; ranking verbal treinado em 5 anos de seleções de analistas; Opposition Strength (Darts-ip); ranking de produtos e serviços; 154k hits/dia revisados por especialistas; o produto é descrito como "risk-prioritization" e "result ranking". **Não divulga** escala do escore, cortes nem métricas. — [Clarivate](https://clarivate.com/intellectual-property/compumark/trademark-watch-analyzer/)
- **Corsearch**: diz minimizar falsos positivos com "expert-reviewed results" e oferece um nível "Automated Watch" que "filters out irrelevant data". O blog sobre IA na vigilância fala de reconhecimento de imagem e de "smarter, more relevant alerts", sem números e sem citar fonética, semântica ou LLM. Em 2019–2020, Katyal observou que a Corsearch retorna menos resultados, com maior proporção de matches fonéticos. A Corsearch comprou o negócio de vigilância da Principium. — [Corsearch blog](https://corsearch.com/resources/3-ways-ai-is-changing-trademark-watching); [Corsearch](https://corsearch.com/resources/smarter-trademark-watching-for-a-crowded-marketplace); [arXiv 2601.17072](https://arxiv.org/pdf/2601.17072)
- **Markify e TrademarkNow**: a Markify usa classificadores "high risk"/"low risk"; a TrademarkNow mostra a "percentage likelihood of riskiness". Ambas ordenam resultados por risco. — [arXiv 2601.17072](https://arxiv.org/pdf/2601.17072)
- Gangjee, citado por Katyal: "for risk-averse commercial clients it is extremely tempting to be guided by clearly defined percentages of similarity", embora especialistas humanos continuem avaliando as listas geradas por algoritmo. — [arXiv 2601.17072](https://arxiv.org/pdf/2601.17072)
- **USPTO**: há patentes de terceiros sobre geração automática de uma "hypothetical likelihood of confusion office action using DuPont factors" e sobre "aural similarity measuring system for text"; vi só os títulos. Katyal descreve o TESS como de algoritmo "unclear". — [USPTO 12406144](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12406144); [USPTO 8346548](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8346548); [arXiv 2601.17072](https://arxiv.org/pdf/2601.17072)

### Inferences
- O controle de volume em vigilância comercial parece ser feito assim:
  1. candidatos amplos;
  2. ranking por similaridade verbal aprendida a partir de seleções de analistas;
  3. um segundo escore de "força de oposição" (sinal mais produtos e serviços, treinado em decisões);
  4. faixas de risco (alto, médio, baixo ou percentual) e revisão humana.

  Para o ColidencIA, isso aponta para **dois escores separados**: "similaridade dos sinais" e "probabilidade de êxito ou relevância". As faixas devem ser calibradas para um orçamento de revisão, e não para um limiar absoluto.
- O INPI está construindo uma busca com IA para examinadores (entrega prevista para dez/2026). Se ela ficar acessível, pode virar baseline ou fonte de sinais para o ColidencIA. Convém monitorar.

### Gaps
- Não encontrei descrição técnica dos algoritmos do TMview, do eSearch plus, do GBD (fonético) nem do novo sistema de busca da USPTO.
- Não identifiquei fornecedores brasileiros de vigilância da RPI que divulguem método. Nenhuma busca retornou documentação técnica de vendors nacionais.
- Nenhum fornecedor publica taxa de falso positivo, alertas por marca por semana ou orçamento de revisão.

---

## 7. LLMs como juízes de colidência: acurácia, prompting, calibração, custo e riscos

### Takeaway
**Não encontrei estudo publicado com acurácia quantitativa de LLMs em colidência de marcas.** A evidência específica de marcas é qualitativa (INTA 2023 e 2026) e aponta inconsistência entre prompts e alucinação de precedentes. A melhor evidência quantitativa vem de **entity matching** (Peeters, Steiner & Bizer, EDBT 2025). Ali, o GPT-4 zero-shot chega a F1 de ~90%, há grande sensibilidade a prompt nos modelos menores, demonstrações selecionadas por similaridade ajudam alguns modelos e prejudicam outros, e fine-tuning de um modelo barato se aproxima dos modelos caros por uma fração do custo.

### Cited Findings
- **INTA (dez/2023)** testou o ChatGPT em pedido, clearance e resposta a office action em várias jurisdições:
  - no clearance, retornou marcas inexistentes no registro austríaco;
  - "when prompted, ChatGPT cited non-existent decisions or statutes";
  - houve inconsistência: "depending on how the prompt was framed, ChatGPT returned a range of different responses";
  - conclusão: "not capable of reliably conducting any of the tested exercises on its own".

  Fonte: [INTA 2023](https://www.inta.org/wp-content/uploads/public-files/advocacy/committee-reports/20231220_ASSESSING-THE-UTILITY-OF-CHATGPT-AS-A-TRADEMARK-PRACTICE-TOOL.pdf)
- **INTA e FTI Consulting (29/06/2026)** publicaram "Exploring the Use of Artificial Intelligence in the Likelihood of Confusion Analysis". O release não traz métricas. Riscos citados: dados enviesados, model drift, saídas opacas e dependência excessiva. Salvaguardas: explicabilidade, auditabilidade, validação contínua e supervisão humana. A IA é apresentada como "decision-support tool". — [INTA 2026](https://www.inta.org/news-and-press/press-releases/inta-publishes-groundbreaking-study-on-the-use-of-ai-in-likelihood-of-confusion-analysis/)
- **Peeters, Steiner & Bizer (EDBT 2025, arXiv v4 out/2024)**, entity matching:
  - GPT-4 zero-shot com F1 de 89,61 (WDC), 95,78 (Abt-Buy) e 76,38 (Amazon-Google). Superou o melhor PLM fine-tuned em 3 de 6 bases.
  - Desvio-padrão do F1 entre 10 prompts: 2,26 no GPT-4 e de 6,18 a 18,54 nos demais modelos.
  - Não existe um prompt ótimo universal.
  - Em in-context learning, demonstrações "related" (por Jaccard) ou "handpicked" melhoraram cerca de 61% das combinações modelo × base. O GPT-4o melhorou em todas as bases (WDC 91,74 com 10-shot related). GPT-4o-mini e Mixtral **perderam** de 4 a 26 pontos de F1 na maioria das bases.
  - Regras de matching no prompt: o GPT-4 perde de 1 a 3 pontos; o Mixtral ganha de 3 a 17.
  - Fine-tuning melhora a maioria dos modelos em 1 a 26 pontos de F1. O GPT-4o-mini fine-tuned atinge desempenho forte "at a fraction of GPT-4o's cost" e generaliza bem entre domínios próximos.
  - Custo em ago/2024, zero-shot WDC: ~US$0,06 por 1.000 prompts (GPT-4o-mini), ~US$0,24 (GPT-4o) e ~US$4,74 (GPT-4). Prompts few-shot ou com regras usam de 1,3 a 11 vezes mais tokens.
  - Recomendação: LLMs quando há muitas entidades "não vistas" e rótulos caros; PLMs quando há muitos dados de treino.

  Fonte: [arXiv 2310.11244v4](https://arxiv.org/html/2310.11244v4)
- Peeters & Bizer (2023), versão com ChatGPT: zero-shot com F1 de 82,35% numa tarefa difícil. Demonstrações selecionadas por similaridade melhoram o F1 em até 7,85%, e regras no prompt dão ganho parecido ao de demonstrações. — [arXiv 2305.03423v2](https://arxiv.org/abs/2305.03423v2)
- O GPT-4 também gera explicações estruturadas (importância e similaridade por atributo). Seus valores de similaridade correlacionam 0,75–0,85 com o cosseno e 0,73–0,83 com o Generalized Jaccard, o que permite agregar padrões globais de erro. — [arXiv 2310.11244v4](https://arxiv.org/html/2310.11244v4)

### Inferences
- Para o refinamento de pares limítrofes no ColidencIA, a evidência de entity matching sugere:
  1. **saída estruturada e forçada**: veredito, sub-escores visual, fonético e conceitual, e justificativa curta;
  2. **few-shot com exemplos recuperados por similaridade** a partir de decisões do INPI ou do próprio analista, mas testando por modelo, porque modelos pequenos podem piorar;
  3. avaliar a **sensibilidade a prompt**, rodando 3 a 5 variações e medindo o desvio; desvio alto sinaliza baixa confiabilidade;
  4. no médio prazo, **fine-tuning de um modelo barato** com as decisões históricas dos analistas;
  5. **nunca** pedir ao LLM que cite precedentes sem RAG, porque ele alucina citações (INTA 2023). Os precedentes devem ser recuperados de uma base e passados no contexto.
- Custo: com algumas centenas a poucos milhares de pares limítrofes por RPI, mesmo modelos de ponta custam pouco por semana segundo os preços de 2024 de Peeters et al. O gargalo real é **confiabilidade e auditabilidade**, não custo. Os preços mudam; é preciso verificar a tabela atual.
- Calibração: tratar o veredito do LLM como mais uma feature no ranker (seção 4), em vez de decisão final. Medir a curva de confiabilidade (veredito × decisão do analista) por faixa de escore.

### Gaps
- Não encontrei nenhum benchmark de LLM em pares de marcas (EUIPO, USPTO ou INPI) com acurácia, nem estudo de calibração de LLM em colidência.
- Não li o relatório completo da INTA de 2026; o release não traz metodologia nem números.

---

## 8. Metodologia de avaliação para um serviço de vigilância: gold sets, recall × carga do analista e calibração de limiares

### Takeaway
Combinando as práticas encontradas, o desenho recomendado tem três partes:
- **gold set a partir de decisões jurídicas reais**: oposições, indeferimentos e "earlier marks" citadas;
- **métricas de ranking por consulta**: recall@k macro, match ratio, rank, NDCG@k e MRR, com intervalos de confiança;
- **curvas de recall × esforço de revisão**, à moda de technology-assisted review, para escolher limiares em função do orçamento de analistas.

### Cited Findings
- Katyal & Kesari: dados sintéticos (troca de letras) "does not reflect the true data generating process"; preferiram recusas 2(d) reais. Mediram recall, precisão, "achou ao menos uma killer mark" e curvas com limite de resultados por consulta. — [arXiv 2601.17072](https://arxiv.org/pdf/2601.17072)
- Vandamme et al.: Match Ratio e Rank; ground truth em oposições, sob a premissa de que oposição implica similaridade relevante; análise estratificada por desfecho; teste estatístico de consistência entre critérios (ID da marca × ID do titular). — [ICAIL 2023](https://orbi.uliege.be/bitstream/2268/322890/1/ICAIL2023.pdf)
- UK IPO: Hit Rate@N com "earlier marks" citadas por examinadores, split 80/20 e monitoramento mensal com retreino. — [GOV.UK ATRS](https://www.gov.uk/algorithmic-transparency-records/ipo-check-if-you-could-register-your-trade-mark-tool)
- Kondrak: recall@k **macro-averaged** por nome, porque há uma relação de compromisso entre recall e corte k. — [ACL C04-1137](https://aclanthology.org/C04-1137.pdf)
- TCC Elasticsearch: P@5, R@5, F1@5, NDCG@5, Success@1 e MRR@10, estratificados por tipo de variação, com IC de 95%. Mostra que é preciso **estratificar o gold set** por tipo de variação (idêntica, lexical, mecânica) e ter tamanho suficiente para separar os melhores sistemas. — [GitHub caiopeternela/tcc](https://github.com/caiopeternela/tcc)
- **Technology-assisted review (Cormack & Grossman, 2016)**: o "target method" é provadamente confiável e atinge 95% de confiabilidade com recall mínimo de 70%. O "knee method" detecta o joelho da curva de ganho (recall × esforço), com confiabilidade empírica parecida e muito menos esforço. — [Cormack & Grossman 2016](https://plg.uwaterloo.ca/~gvcormac/reliability/cormackgrossman16.pdf)
- Yang, Lewis & Frieder (2021): as regras clássicas cumprem metas de recall alto, mas passam do ponto em metas mais baixas. As regras propostas acertam várias metas de recall com custo menor. — [arXiv 2106.09871](https://arxiv.org/pdf/2106.09871)
- Stevenson & Bin-Hezam (2023) compararam métodos de parada, incluindo uma versão generalizada do target method, em CLEF, TREC Total Recall e TREC Legal. — [arXiv 2311.08597](https://arxiv.org/pdf/2311.08597)
- Christen: pequenas mudanças de limiar podem derrubar a qualidade drasticamente. — [ANU](https://researchportalplus.anu.edu.au/en/publications/a-comparison-of-personal-name-matching-techniques-and-practical-i/)
- O TCC do IFPI é um exemplo de erro a evitar: gold set só com positivos produz recall trivial de 100%. — [IFPI](https://bia.ifpi.edu.br/jspui/bitstream/123456789/3060/4/2023_tcc_mmtorres.pdf)

### Inferences
- **Gold set do ColidencIA**, em três fontes:
  - **(a) positivos "fortes"**: oposições e indeferimentos do INPI por colidência (art. 124, XIX) envolvendo marcas do portfólio ou de terceiros, extraídos da RPI histórica;
  - **(b) decisões dos analistas** sobre alertas passados (aceito, descartado, motivo), que também fornecem negativos difíceis;
  - **(c) uma amostra aleatória estratificada** de pares não alertados, revisada às cegas, para estimar o recall perdido no blocking.

  Os pares devem ser estratificados por tipo (idêntico, núcleo idêntico, fonético, ortográfico, conceitual ou tradução, várias palavras) e por afinidade de classe.
- **Métricas**:
  - recall@k por marca do portfólio e recall global dado um orçamento B de alertas por semana (ex.: B = 200, 500, 1.000);
  - precisão no orçamento;
  - NDCG@k com relevância graduada (oposição recomendada > monitorar > irrelevante);
  - **recall do blocking**, medido isoladamente: a fração dos positivos que sobrevive a cada estágio da cascata.
- **Calibração de limiares**: traçar a curva de ganho (recall acumulado × nº de alertas revisados) por RPI e escolher o corte pelo joelho, ou por uma meta de recall com IC (estilo target method). Recalibrar periodicamente, porque o volume da RPI e a composição do portfólio mudam (model drift, mencionado pela INTA e pelo UK IPO).

### Gaps
- Não encontrei relatos públicos de fornecedores sobre orçamento de revisão ou alertas por marca vigiada.
- Não encontrei metodologia publicada de avaliação de serviços de vigilância, distinta da avaliação de busca e clearance.
- A aplicação de regras de parada de TAR à vigilância de marcas é inferência minha; não achei fonte que a faça.
