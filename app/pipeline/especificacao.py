"""
Camada 3 — Filtro de especificação/afinidade.
Combina três estratégias: tabela de correlatas, classes colidentes,
similaridade semântica (embeddings multilíngues, com fallback TF-IDF).
"""
from __future__ import annotations

import csv
import json
import logging
import os
from functools import lru_cache

from ..config import (
    AFINIDADE_MERCADO_ATIVA,
    AFINIDADE_MERCADO_MINIMA,
    AFINIDADE_MERCADO_SO_REDUZ,
    AFINIDADE_MESMA_CLASSE_PISO,
    AFINIDADE_TRANSVERSAL,
    CLASSES_TRANSVERSAIS,
    COLLISIONS,
    DATA_DIR,
    THRESHOLD_ESPECIFICACAO,
)
from ..utils.embeddings import cosseno, embeddings_disponivel, encode_textos
from .mercados import afinidade_especificacao, descrever

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Carregamento de dados de referência
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _carregar_correlatas() -> dict[tuple[int, int], float]:
    """Carrega especificacoes_correlatas.csv como dict {(ncl_a, ncl_b): afinidade}."""
    path = os.path.join(DATA_DIR, "especificacoes_correlatas.csv")
    resultado: dict[tuple[int, int], float] = {}
    if not os.path.exists(path):
        return resultado
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                a = int(row.get("ncl_a", 0))
                b = int(row.get("ncl_b", 0))
                af = float(row.get("afinidade", 0))
                resultado[(a, b)] = af
                resultado[(b, a)] = af
            except (ValueError, KeyError):
                pass
    return resultado


@lru_cache(maxsize=1)
def _carregar_traducoes() -> dict[str, str]:
    """Carrega traducoes.json como dict {termo_en: termo_pt}."""
    path = os.path.join(DATA_DIR, "traducoes.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Estratégia 3A — Tabela de correlatas
# ---------------------------------------------------------------------------

def _afinidade_correlatas(ncl_a: int, ncl_b: int) -> float:
    correlatas = _carregar_correlatas()
    return correlatas.get((ncl_a, ncl_b), 0.0)


# ---------------------------------------------------------------------------
# Estratégia 3B — Classes colidentes
# ---------------------------------------------------------------------------

def _afinidade_classes(ncl_a: int, ncl_b: int) -> float:
    if ncl_a == ncl_b:
        return 0.95
    af_tabela = _afinidade_correlatas(ncl_a, ncl_b)
    # Transversal (35) e não-classificada (0): o CSV pode refinar para cima, mas
    # nunca abaixo de AFINIDADE_TRANSVERSAL — é o piso mínimo destas classes.
    if ncl_a in CLASSES_TRANSVERSAIS or ncl_b in CLASSES_TRANSVERSAIS:
        return max(af_tabela, AFINIDADE_TRANSVERSAL)
    if ncl_a == 0 or ncl_b == 0:
        return max(af_tabela, AFINIDADE_TRANSVERSAL)
    if af_tabela > 0:
        return af_tabela
    if ncl_b in COLLISIONS.get(ncl_a, []) or ncl_a in COLLISIONS.get(ncl_b, []):
        return 0.60
    return 0.0


@lru_cache(maxsize=4096)
def classes_afins(ncl_a: int, ncl_b: int) -> bool:
    """
    Retorna True se as classes NCL a e b têm afinidade real >= 0.60.

    Fonte única de verdade para "classes colidem" — a MESMA regra material
    usada pela elegibilidade de blocking do C2 (_classes_elegiveis): cobre
    mesma classe (0.95), afinidade tabelada em especificacoes_correlatas.csv,
    classes transversais/não-classificada (piso AFINIDADE_TRANSVERSAL) e o
    fallback da matriz COLLISIONS (0.60). Substitui classes_colidem() (que
    usa só COLLISIONS) nos pontos que gravam/decidem colidência de fato,
    para que um par elegível via CSV não chegue ao relatório com o flag
    "não colidem".
    """
    return _afinidade_classes(ncl_a, ncl_b) >= 0.60


# ---------------------------------------------------------------------------
# Estratégia 3C (legado) — TF-IDF cosine similarity
# Mantido como fallback caso os embeddings não estejam disponíveis.
# ---------------------------------------------------------------------------

def _afinidade_tfidf(spec_a: str, spec_b: str) -> float:
    if not spec_a or not spec_b:
        return 0.0
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vect = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        tfidf = vect.fit_transform([spec_a, spec_b])
        sim = cosine_similarity(tfidf[0], tfidf[1])[0][0]
        return float(sim)
    except Exception:
        return 0.0


def _construir_indice_tfidf(candidatos: list[dict]) -> dict[str, object]:
    """
    Vetoriza todas as especificações únicas em um único fit (fallback TF-IDF).

    Substitui o fit por par (um TfidfVectorizer treinado para cada candidato),
    que era O(pares) fits — com dezenas de milhares de pares, minutos de CPU.
    O fit único também usa IDF do corpus real (termos comuns a muitas specs
    pesam menos), estatisticamente mais correto que IDF de 2 documentos.

    Retorna {texto: vetor_esparso_L2} — o cosseno entre dois textos é o
    produto escalar dos vetores (TfidfVectorizer normaliza L2 por padrão).
    """
    textos_unicos: list[str] = []
    vistos: set[str] = set()
    for par in candidatos:
        for chave in ("spec_base", "spec_rpi"):
            txt = (par.get(chave) or "").strip()
            if txt and txt not in vistos:
                vistos.add(txt)
                textos_unicos.append(txt)
    if not textos_unicos:
        return {}
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        vect = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        matriz = vect.fit_transform(textos_unicos)
        return {txt: matriz[i] for i, txt in enumerate(textos_unicos)}
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Estratégia 3C — Similaridade semântica via embeddings
# ---------------------------------------------------------------------------

def _construir_indice_embeddings(candidatos: list[dict]) -> dict[str, "np.ndarray"]:
    """Codifica todos os textos de especificação únicos em uma única chamada."""
    textos_unicos: list[str] = []
    vistos: set[str] = set()
    for par in candidatos:
        for chave in ("spec_base", "spec_rpi"):
            txt = (par.get(chave) or "").strip()
            if txt and txt not in vistos:
                vistos.add(txt)
                textos_unicos.append(txt)

    if not textos_unicos:
        return {}

    embeddings = encode_textos(textos_unicos)
    if embeddings is None:
        return {}

    return {txt: emb for txt, emb in zip(textos_unicos, embeddings)}


# ---------------------------------------------------------------------------
# Camada 3 principal
# ---------------------------------------------------------------------------

def camada3(
    candidatos: list[dict],
    descartados: list[dict] | None = None,
    usar_mercados: bool | None = None,
) -> list[dict]:
    """
    Filtra candidatos pela afinidade de especificação.
    Mantém apenas pares com score_spec ≥ THRESHOLD_ESPECIFICACAO.

    Estratégia de combinação:
        - sc_3a: tabela de correlatas (manual, alta confiança quando existe)
        - sc_3b: classes NCL (igual = 0.8, colidente = 0.7, senão 0)
        - sc_3c: similaridade semântica via embeddings (0.0-1.0)

    A modulação semântica reduz score_spec quando o spec semântico contradiz
    o sinal de classe — i.e., classes podem colidir formalmente mas se os
    textos descrevem produtos genuinamente diferentes, score_spec é dampened.
    Isso ataca os falsos positivos do tipo "mesma classe, conteúdo distinto".

    Decisão de design: alertas C1 (nome idêntico) cross-class sem afinidade
    real também são descartados aqui — alto renome (art. 125 LPI) é exceção
    rara, avaliada manualmente fora do pipeline.

    Afinidade de mercado (mercados.py): quando as duas especificações são
    legíveis, ela substitui o sinal de classe — a especificação prevalece
    sobre a classe, como no Manual. Abaixo de AFINIDADE_MERCADO_MINIMA nem o
    nome idêntico escapa. Pares que passariam antes e saem por esta regra vão
    para `descartados` (se for lista), com "motivo_portao".
    """
    usar_mercados = AFINIDADE_MERCADO_ATIVA if usar_mercados is None else usar_mercados
    if not candidatos:
        return []

    usar_embeddings = embeddings_disponivel()
    indice_emb: dict[str, object] = {}
    indice_tfidf: dict[str, object] = {}
    if usar_embeddings:
        logger.info("Camada 3: usando embeddings semânticos para %d candidatos", len(candidatos))
        indice_emb = _construir_indice_embeddings(candidatos)
    else:
        logger.info("Camada 3: embeddings indisponíveis — usando TF-IDF fallback")
        indice_tfidf = _construir_indice_tfidf(candidatos)

    aprovados: list[dict] = []

    for par in candidatos:
        ncl_a = par.get("ncl_base", 0)
        ncl_b = par.get("ncl_rpi", 0)
        spec_a = (par.get("spec_base") or "").strip()
        spec_b = (par.get("spec_rpi") or "").strip()

        sc_3a = _afinidade_correlatas(ncl_a, ncl_b)
        sc_3b = _afinidade_classes(ncl_a, ncl_b)

        if usar_embeddings and indice_emb:
            emb_a = indice_emb.get(spec_a)
            emb_b = indice_emb.get(spec_b)
            sc_3c = cosseno(emb_a, emb_b)
        elif indice_tfidf:
            va = indice_tfidf.get(spec_a)
            vb = indice_tfidf.get(spec_b)
            if va is not None and vb is not None:
                # Vetores L2-normalizados: produto escalar = cosseno
                sc_3c = float((va @ vb.T).toarray()[0, 0])
            else:
                sc_3c = 0.0
        else:
            sc_3c = _afinidade_tfidf(spec_a, spec_b)

        # Modulação semântica: o sinal de classe é confirmado/temperado pela
        # similaridade semântica REAL. Aplicada somente com embeddings (TF-IDF
        # é ruidoso demais para servir de confirmação). Se os textos descrevem
        # domínios genuinamente distintos (sc_3c baixo), reduz-se a contribuição
        # de "mesma classe NCL" — atacando o falso positivo do tipo "compartilham
        # classe formal mas o produto é outro".
        if usar_embeddings and sc_3b > 0 and spec_a and spec_b:
            fator_confirmacao = 0.25 + 0.75 * min(1.0, sc_3c / 0.40)
            sc_3b_aj = sc_3b * fator_confirmacao
        else:
            sc_3b_aj = sc_3b

        score_spec = max(sc_3a, sc_3b_aj, sc_3c)

        # Escape do bypass de classe (C2): marca quase-idêntica cross-class é
        # caso de vigilância (alto renome, art. 125 LPI) que o C4/C5 decide —
        # não pode ser descartada aqui só porque a especificação diverge.
        # score_spec é gravado normalmente (não inventado) para que C4/C5
        # avaliem o mérito real do par.
        escapa_bypass = bool(par.get("bypass_classe")) or par.get("score_nucleo", 0.0) >= 0.92
        passaria_antes = score_spec >= THRESHOLD_ESPECIFICACAO or escapa_bypass
        score_spec_antes = score_spec

        am = afinidade_especificacao(
            spec_a, ncl_a, spec_b, ncl_b, par.get("marca_base", ""), par.get("marca_rpi", ""),
        ) if usar_mercados else None
        if am is not None and am.confiavel:
            af_m = am.afinidade
            if ncl_a == ncl_b:
                af_m = max(af_m, AFINIDADE_MESMA_CLASSE_PISO)
            score_spec = min(score_spec, af_m) if AFINIDADE_MERCADO_SO_REDUZ else af_m
            if af_m < AFINIDADE_MERCADO_MINIMA:
                escapa_bypass = False
        elif am is not None and am.mercados_a and am.mercados_b and not AFINIDADE_MERCADO_SO_REDUZ:
            # Leitura parcial: a especificação só pode somar evidência.
            score_spec = max(score_spec, am.afinidade)

        if score_spec >= THRESHOLD_ESPECIFICACAO or escapa_bypass:
            updated = dict(par)
            updated["score_spec"] = round(score_spec, 4)
            updated["score_spec_semantico"] = round(sc_3c, 4)
            updated["camada_deteccao"] = 3
            if am is not None:
                updated["af_mercado"] = round(am.afinidade, 4)
                updated["af_mercado_confiavel"] = am.confiavel
                updated["mercados_par"] = descrever(am)
            aprovados.append(updated)
        elif passaria_antes and descartados is not None:
            removido = dict(par)
            removido["score_spec"] = round(score_spec, 4)
            removido["score_spec_antes"] = round(score_spec_antes, 4)
            removido["motivo_portao"] = f"sem afinidade de mercado: {descrever(am)}"
            descartados.append(removido)

    return aprovados
