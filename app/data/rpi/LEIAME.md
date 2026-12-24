# Base RPI Marcas (INPI) — para o ColidencIA

Base compacta montada a partir do XML da Revista da Propriedade Industrial (seção de marcas,
`https://revistas.inpi.gov.br/txt/RM{numero}.zip`). Lê **todos os despachos** de cada `<processo>`
(o parser do projeto filtra só alguns).

- **Edições:** 260, de **RM2661 (04/01/2022)** a **RM2920 (22/12/2026)**, sem lacunas. Nenhuma edição falhou
  no fim. Cinco (RM2872, RM2854, RM2851, RM2762, RM2725) esgotaram as 4 tentativas na primeira passada, por
  corte de conexão no proxy ou 503 ocasional, e foram baixadas na repescagem.
- **Formato:** o mesmo em toda a janela (mesmas tags e atributos de RM2919/RM2920). Não foi preciso parar por
  mudança de layout.
- **Gerado em:** 23/12/2026. Nenhum XML ou zip foi guardado: cada edição foi aberta num diretório temporário
  próprio, lida e apagada.


> **Neste repositório** ficam só as 4 tabelas pequenas (antes chamadas `para_repositorio/`), em `app/data/rpi/`, com 19 MB.
>
> A base completa tem 1,33 GB e fica fora do git. Para refazê-la do zero (cerca de 2 h), rode os scripts de `scripts/base_rpi/` com `RPI_BASE` apontando para uma pasta local. Os scripts baixam de `revistas.inpi.gov.br`.
>
> **Revisão (dez/2026): como ler os números de `pares_inpi_colidencia`**
> - `anterior_encontrado = True` quer dizer que o processo aparece em **qualquer** despacho da janela, mesmo sem os dados da marca. Por isso os 63% enganam:
>   - em 33% dos "encontrados" (149.780 pares), `marca_anterior` está vazio;
>   - o nome citado no texto (`nome_anterior_citado`) cobre 97% desses casos;
>   - 76% de todos os pares têm os nomes dos dois lados.
> - `marca_indeferida` está vazio em 87% dos pares de 2022, 26% de 2023 e no máximo 4% de 2024 em diante.
> - Os termos não passaram por remoção de stopwords ("de", "do", "da" aparecem no topo). Filtre ao usar.

## Arquivos

| caminho | o que é | tamanho |
|---|---|---|
| `publicacoes/RM{n}.parquet` | tabela 1, um arquivo por edição | 957,7 MB (260 arquivos) |
| `indeferimentos.parquet` | tabela 2 | 59,8 MB |
| `pares_inpi_colidencia.parquet` | tabela 3 | 87,3 MB |
| `termos_por_classe.parquet` / `termos_por_classe_bigramas.parquet` | tabela 4 | 5,2 MB / 9,9 MB |
| `termos_indeferidos_vi.parquet` | tabela 5 | 2,2 MB |
| `sobrestamentos.parquet` | extra: anterioridades que sobrestaram o exame | 1,6 MB |
| `_aux/processos.parquet` | consulta: última marca/classes/titular conhecidos de cada processo | 85,0 MB |
| `_por_edicao/` | extratos por edição (citações e apostilas), refeitos pelos scripts | 96,2 MB |
| `_estado/checkpoint.json` | edições processadas, métricas e impressão digital do formato | 2,2 MB |
| `_estado/etapa1.log`, `etapa2_resumo.json`, `verifica_final.txt` | logs, resumo das agregações e saída da verificação | — |
| `para_repositorio/` | versão agregada e pequena, pronta para ir ao git | **19,8 MB** |
| `scripts/` | código para atualizar e reproduzir | — |

Total: 1,33 GB. Tudo em Parquet (zstd). Para ler: `duckdb` (`select * from 'publicacoes/*.parquet'`),
`pandas.read_parquet` ou `pyarrow`.

## Esquema

### 1. `publicacoes/` — uma linha por (processo, despacho, classe NICE)
7.557.080 linhas, 7.252.164 despachos, 3.254.728 processos distintos, 2.031.530 IPAS009.

| coluna | descrição |
|---|---|
| `rpi`, `data_rpi` | número e data da edição |
| `processo` | número do processo (texto, 9 dígitos) |
| `despacho_seq`, `n_despachos` | posição do despacho no processo (0..n-1) e total; 0,58% dos processos têm mais de um numa edição |
| `despacho_codigo`, `despacho_nome` | ex.: `IPAS009`, "Publicação de pedido de registro para oposição..." |
| `marca`, `apresentacao`, `natureza`, `tem_elemento_marca` | nome, apresentação e natureza da marca. **Só alguns despachos trazem `<marca>`** (IPAS009, IPAS158, IPAS756, IPAS770 e parte do IPAS270). O IPAS024 não traz. |
| `ncl`, `ncl_codigo_original`, `ncl_status`, `classe_seq`, `n_classes` | classe NICE (1–45), o código como veio, o `<status>` da classe, e a posição/total de classes. Sem classe NICE (2,1 milhões de linhas: petições, registros antigos com classe nacional): uma linha com `ncl` nulo. |
| `especificacao`, `traducao_especificacao` | especificação da classe (tradução só em Madri) |
| `classe_nacional` | classe nacional antiga (`"25:10,20"` = classe:subclasses), para registros antigos |
| `titular`, `titular_uf`, `titular_pais`, `titulares_outros` | primeiro titular e os demais (separados por ` \| `) |
| `procurador` | procurador do processo |
| `texto_complementar`, `texto_sobrestamento` | texto do despacho (espaços normalizados) |
| `apostila` | elemento `<apostila>` do processo (ex.: "SEM DIREITO AO USO EXCLUSIVO DA PALAVRA ...") |
| `sobrestadores` | `processo:marca \| ...` do elemento `<sobrestadores>` |
| `classes_vienna`, `madri_inscricao`, `data_deposito`, `data_concessao`, `data_vigencia` | demais dados do processo |
| `protocolo_*` | petição ligada ao despacho (`<protocolo>`), quando houver; nas notificações de oposição IPAS423 o XML **não** traz o opoente |

### 2. `indeferimentos.parquet` — uma linha por (despacho, classe)
469.823 linhas, 441.140 despachos. Para contar decisões use `classe_seq = 0`.

Entram **todos os IPAS024** (426.779), mais os despachos de recurso, nulidade e Madri cujo texto cita
marcas anteriores. Códigos incluídos (despachos com citação):

| código | nome | despachos |
|---|---|---|
| IPAS024 | Indeferimento do pedido | 426.779 |
| IPAS774 | Indeferimento de designação (Madri) | 5.445 |
| IPAS781 | Deferimento parcial de designação (Madri) | 3.982 |
| IPAS235 | Recurso não provido (decisão mantida) | 2.623 |
| IPAS530 | Requerimento provido (nulo o registro) | 1.386 |
| IPAS236 | Notificação de novo impedimento legal em grau de recurso | 596 |
| IPAS658 | Indeferimento do pedido (em retificação) | 212 |
| IPAS531 / IPAS534 | Requerimento provido (outros) / provido parcialmente | 30 / 30 |
| IPAS437 | Notificação de instauração de nulidade de ofício | 21 |
| IPAS271 / IPAS337 | Indeferimento da petição (caducidade etc.; `resultado` = indeterminado, sem pares) | 14 / 1 |
| IPAS775 | Indeferimento de designação (em retificação) | 13 |
| IPAS237 | Recurso provido (reformada para Deferimento), mas o texto diz "mantido o indeferimento" | 5 |
| IPAS975, IPAS1030, IPAS532 | raros | 1 cada |

A maior parte dos despachos de recurso e de nulidade **não tem texto** no XML: 82.876 dos 87.871 IPAS235,
48.025 dos 48.395 IPAS237 e 37.648 dos 38.505 IPAS532. Só os que têm texto e citam anterioridades entram aqui.

| coluna | descrição |
|---|---|
| `rpi`, `data_rpi`, `processo`, `despacho_seq`, `despacho_codigo`, `despacho_nome` | identificação |
| `grupo` | indeferimento / designacao_madri / recurso / nulidade / indeferimento_outros |
| `resultado` | `colidente` (a anterioridade prevaleceu; 440.506 despachos), `notificacao` (IPAS236/IPAS437/IPAS1030, ainda não é decisão final; 618), `indeterminado` (indeferimento de petição; 15), `revisto` (1). Vem do texto ("mantido o indeferimento", "nulo o registro", "reproduz ou imita"...), que prevalece, e depois do nome do despacho |
| `marca`, `marca_fonte`, `apresentacao` | nome da marca indeferida. **Vem de outra publicação do mesmo processo** (em geral o IPAS009 de ~75 semanas antes); `marca_fonte` diz qual (ex.: `RM2851 IPAS009`) |
| `ncl`, `classe_seq`, `n_classes`, `especificacao`, `classe_nacional` | classe e especificação do pedido indeferido (da própria publicação) |
| `titular`, `titular_uf`, `titular_pais` | titular do pedido indeferido |
| `inciso` (texto `"XIX;V"`), `incisos` (lista) | incisos do art. 124 mencionados no texto ("inciso XIX do Art. 124", "art. 124, XIX", "inc. XIX do art. 124") |
| `artigos` | artigos da LPI mencionados (124, 125, 128, 129...) |
| `anteriores_citados` | lista de `{processo, nome, ncl_citacao}`: as **anterioridades impeditivas**, ou seja, "Processo 919884253 (FOUND 4 U)", "Registros impeditivos: ...", "anterioridade do(s) registro(s): N", "REG. Nº N". `ncl_citacao` vem do formato por classe "NCL(12-0)5: Processo ..." |
| `anteriores_consignadas` | lista de `{processo, nome}`: anterioridades "ainda não decididas, consideradas igualmente colidentes" ("Fica ainda consignada...", "consigna-se para eventual recurso...") |
| `outras_citacoes` | alto renome (art. 125) e outras menções a processos ("já possui marca idêntica nº...", "registro nº N") |
| `n_anteriores_citados` | tamanho de `anteriores_citados` |
| `texto_completo` | texto do despacho |

### 3. `pares_inpi_colidencia.parquet` — um par por (despacho, processo indeferido, processo anterior)
729.661 pares de 435.322 processos anteriores distintos. Vêm dos despachos acima que citam o inciso XIX (ou
nenhum inciso, como "Fica mantido o indeferimento ... em face da anterioridade N"). Ficam de fora o alto renome
e a menção à marca do próprio requerente.

- `tipo_citacao`: `impeditiva` (644.513) ou `consignada` (85.148).
- **Recorte principal: IPAS024 + impeditiva = 613.413 pares.**

| coluna | descrição |
|---|---|
| `rpi`, `data_rpi`, `despacho_codigo`, `grupo`, `resultado`, `incisos`, `tipo_citacao` | origem do par |
| `processo_indeferido`, `marca_indeferida`, `apresentacao_indeferida` | lado indeferido (marca buscada em toda a base) |
| `ncl_indeferido`, `ncls_indeferido`, `especificacao_indeferida`, `classe_nacional_indeferido` | classe escolhida: a da citação por classe; senão, a que o anterior também tem; senão, a primeira. Mais todas as classes |
| `titular_indeferido`, `titular_uf_indeferido`, `titular_pais_indeferido` | |
| `processo_anterior`, `nome_anterior_citado`, `ncl_citacao` | como aparece no texto do INPI |
| `anterior_encontrado` | o processo anterior aparece em alguma publicação da base (qualquer despacho, qualquer edição) |
| `marca_anterior`, `apresentacao_anterior`, `ncl_anterior`, `ncls_anterior`, `especificacao_anterior`, `classe_nacional_anterior`, `titular_*_anterior` | dados do anterior na base. `ncl_anterior` é a mesma classe do indeferido quando o anterior a tem; senão, a menor classe dele |
| `mesma_classe` | o anterior tem na base a mesma classe NICE do lado indeferido |
| `anterior_primeira_rpi`, `anterior_ultima_rpi`, `anterior_despachos` | em que edições e despachos o anterior aparece |
| `texto_completo` | texto do despacho |

**Marca anterior encontrada na base:**

| recorte | fração |
|---|---|
| todos os pares | 63,0% |
| IPAS024 / impeditiva | **58,3%** |
| consignadas (pedidos recentes) | 98,3% |
| com nome da marca anterior | 42,5% |
| com classe/especificação do anterior | 44,7% |
| com nome da marca indeferida | 76,8% (2022: 11,9%; 2023: 73,8%; 2024: 96,3%; 2025: 98,2%; 2026: 99,5%) |

**Pares IPAS024/impeditiva com anterior encontrado, por ano do indeferimento:** 2022 50,6%; 2023 54,4%;
2024 58,9%; 2025 60,3%; 2026 65,3%.

Quando o anterior tem classe na base, ela coincide com a do indeferido em 92,5% dos pares. Conferência da
junção: o nome citado no texto é igual ao nome da marca na base (normalizado) em **99,2%** dos 293.497
pares comparáveis.

### 4. `termos_por_classe.parquet` e `termos_por_classe_bigramas.parquet`
Base: os 2.031.303 pedidos distintos publicados em **IPAS009** na janela. Normalização: minúsculas, sem
acento, só letras e dígitos, palavras com 2+ caracteres. Stopwords como "de", "do" e "da" **não** foram
removidas. Bigramas são pares de palavras adjacentes, as duas com 2+ caracteres.

Titular normalizado: sem acento, minúsculas, sem pontuação, sem sufixos societários (ltda, me, epp, eireli,
s/a, ltd, inc...) e sem números de 6+ dígitos (CPF/CNPJ de MEI).

| coluna | descrição |
|---|---|
| `ncl`, `termo` | classe e palavra (ou bigrama) |
| `n_pedidos` | pedidos distintos com o termo na classe |
| `n_titulares` | titulares distintos com o termo na classe |
| `frac_titulares_classe` | `n_titulares / n_titulares_classe` |
| `frac_pedidos_classe` | `n_pedidos / n_pedidos_classe` |
| `n_pedidos_classe`, `n_titulares_classe` | totais da classe |

Linhas: 1.211.170 unigramas e 1.858.071 bigramas.

### 5. `termos_indeferidos_vi.parquet` — termos que o INPI tratou como de uso comum
71.846 linhas (termo, classe), de 107.887 registros brutos.

Origens (coluna `origens`):

| origem | registros | o que é |
|---|---|---|
| `vi_nome_da_marca` | 35.899 | indeferimento pelo inciso VI sem termo entre aspas; o termo é o nome da marca |
| `vi_termo_citado` | 2.887 | termo entre aspas no texto do VI |
| `apostila_citado` | 64.242 | "sem direito ao uso exclusivo da palavra/expressão 'X'", no elemento `<apostila>` ou no texto-complementar |
| `apostila_sem_aspas` | 3.291 | a mesma ressalva, com o termo sem aspas |
| `apostila_elementos_nominativos` | 1.568 | "dos elementos nominativos"; o termo é o nome da marca |

As aspas trocadas por `?` na fonte (ex.: `?SITE?`) são tratadas.

| coluna | descrição |
|---|---|
| `termo` | normalizado como na tabela 4, expressão inteira |
| `termo_original` | grafia mais frequente |
| `classe` | NCL, ou `"NAC 35:10"` para classe nacional antiga |
| `ncl` | classe NICE, quando houver |
| `ocorrencias` | pares (processo, origem) distintos |
| `n_processos` | processos distintos |
| `origens` | origens que geraram o termo |
| `exemplo_texto`, `exemplo_processo` | exemplo da ocorrência mais recente |
| `primeira_rpi`, `ultima_rpi` | primeira e última edição em que o termo aparece |

8.785 despachos VI ficaram sem termo, porque não há termo citado nem nome da marca na base (quase todos de 2022).

### Extra: `sobrestamentos.parquet`
162.479 linhas, 60.677 processos. Anterioridades que sobrestaram o exame (IPAS142, IPAS771, IPAS499), tiradas
do texto e do elemento `<sobrestadores>`. São conflitos apontados pelo examinador e ainda pendentes; podem
servir de pares fracos.

## Verificação contra as contagens de referência

- **RM2920:** 9.553 IPAS009 ✔, 2.386 IPAS024 ✔, 664 IPAS423 ✔.
  - IPAS024 que citam o art. 124: **2.328**, contra 2.329 da referência. Os 58 que não citam foram
    conferidos um a um: 44 são art. 128, 6 art. 125, 2 art. 122 e 6 não citam artigo nenhum; nenhum menciona "124".
- **RM2919 + RM2920:**
  - 4.892 indeferimentos ✔ e 471 pelo inciso VI ✔.
  - **4.232 pelo XIX** (referência 4.223) e **6.889 anteriores impeditivas** (referência 6.881).
  - A diferença tem explicação: 9 processos trazem o IPAS024 seguido de outro despacho (IPAS428/IPAS1054).
    Medindo só o *último* despacho de cada processo, a base reproduz **4.883 / 4.223 / 6.882**. Ou seja, a
    referência foi medida guardando um despacho por processo, e esta base lê todos.
  - As 6.889 impeditivas são as 6.895 ocorrências de `Processo N (` menos 6 que estão no trecho
    "Fica ainda consignada" e entram como consignadas.

## Limitações

1. **O IPAS024 não traz o nome da marca.** O nome vem do IPAS009 do mesmo processo, publicado ~75 semanas
   antes. Para indeferimentos de 2022 e do começo de 2023 esse IPAS009 é anterior à janela, e só 12% dos de
   2022 têm nome. Remédio: baixar mais ~80 edições anteriores a RM2661 só para completar nomes.
2. **Marcas anteriores antigas** (registros dos anos 1980–2000) só aparecem na base se tiveram algum despacho na
   janela. Por isso 41,7% dos pares IPAS024 ficam só com o número e o nome citado no texto, sem classe e sem
   especificação do anterior.
3. `incisos` lista os incisos **mencionados**. Nos textos-padrão do IPAS024 isso é exato. Em decisões longas
   (oposições de 2022) pode incluir inciso afastado ("improcedentes as alegações do inciso XIX"). Esses casos
   não geram pares, porque não há lista de anterioridades.
4. **Não há exemplos negativos.** Marcas julgadas não colidentes (oposições improcedentes, recursos providos)
   não foram extraídas de forma estruturada. 12 edições têm aviso de IPAS024 "XIX sem citação", 55 casos no
   total. São listas vazias na própria fonte (`...da LPI: .`) ou decisões de oposição de 2022 que discutem e
   afastam o XIX.
5. **Apostilas:** o elemento `<apostila>` vem quase todo em IPAS270 ("Deferimento da petição", 63.589
   processos), ou seja, em registros com alguma petição deferida na janela, não em concessões novas. A leitura
   de ressalvas sem aspas (`apostila_sem_aspas`, 3.291) é heurística.
6. **O nome da anterioridade citada é heurístico:** "(NOME)" ou "- NOME" logo depois do número. Quando vários
   números dividem um nome, só o último recebe o nome. 232 citações de RM2919+2920 ficaram sem nome (inclui 20
   com "()" vazio na fonte).
7. **A coluna `resultado` é uma regra simples**, em que o texto prevalece sobre o nome do código. Os 5 IPAS237
   ("Recurso provido") e o IPAS532 ("Requerimento não provido") com citação dizem no texto "mantido o
   indeferimento" ou "Registro nulo", por isso ficaram `colidente`.
8. Os termos por classe incluem preposições e não fazem lematização nem tratam plural.
9. A diferença de 1 no art. 124 de RM2920 (2.328 contra 2.329) não foi reproduzida.

## `para_repositorio/` (19,8 MB no total)

| arquivo | conteúdo | tamanho |
|---|---|---|
| `pares_inpi_colidencia.parquet` | todos os 729.661 pares, sem `texto_completo`, sem as especificações e sem titulares, com números de processo como `int32`, ordenados por processo anterior. Especificações e titulares estão na tabela completa ou em `_aux/processos.parquet` | 15,2 MB |
| `termos_por_classe.parquet` | 328.550 linhas; termos com `n_pedidos >= 2`. Termo ausente = 0 ou 1 pedido na classe | 1,4 MB |
| `termos_por_classe_bigramas.parquet` | 242.076 linhas; `n_pedidos >= 2` | 1,3 MB |
| `termos_indeferidos_vi.parquet` | todas as linhas, `exemplo_texto` cortado em 200 caracteres | 1,8 MB |

## Como atualizar com uma edição nova

As edições saem às terças. RM2921 deve ser de 29/12/2026.

```bash
cd /tmp   # rode fora de qualquer diretório com dados baixados
S=scripts/base_rpi
export RPI_BASE=dados_rpi   # pasta da base completa (fora do git)
python3 -I $S/rpi_etapa1.py --de 2921 --ate 2921   # baixa, valida o formato, grava publicacoes/RM2921.parquet e extratos
python3 -I $S/rpi_etapa2.py                         # refaz as tabelas agregadas e para_repositorio (~1,5 min)
python3 -I $S/verifica_final.py                     # contagens, amostras, tamanhos, falhas
```

- **Etapa 1 é retomável.** Pula edições com `status: ok` no checkpoint e tenta de novo as que falharam.
  Baixa uma edição por vez, com 2 s de pausa entre downloads, até 4 tentativas (espera de 5/15/45 s, retomada
  por Range) e 60 s de pausa depois de uma falha.
- **Etapa 1 para** com HTTP 401/403/429 (recusa/bloqueio), com 3 respostas 503 seguidas, com 3 edições falhando
  em sequência, ou quando o formato muda: tags/atributos críticos ausentes, número ou data da revista
  inconsistentes, mais de 10% de IPAS024 sem fundamento reconhecido, ou mais de 10% dos XIX sem citação.
- O zip é aberto num diretório temporário novo, validado (um só XML, sem caminhos, limite de tamanho e de taxa
  de compressão) e apagado junto com o XML depois da leitura.
- **Mudou o extrator** (`rpi_lib.py`)? Rode `python3 -I $S/rpi_reextrair.py`: regenera `_por_edicao/` a partir de
  `publicacoes/` sem baixar nada (alguns minutos). Depois rode a etapa 2. Não rode junto com a etapa 1: as
  duas gravam o checkpoint.
- **Para manter uma janela móvel de 5 anos:** apague `publicacoes/RM{n}.parquet`, `_por_edicao/*/RM{n}.parquet`
  e a entrada `n` do checkpoint das edições velhas, e rode a etapa 2.
- Dependências: Python 3.13, `lxml`, `pyarrow` e `duckdb` (instalados com pip), além do `curl`.
- Os caminhos estão fixos no início dos scripts (`BASE`, `WORK`). Ajuste se mover a base.
