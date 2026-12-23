"""
Afinidade por especificação via "mercados".

O Manual de Marcas do INPI decide a afinidade item a item (natureza,
finalidade, canais de venda, público, complementaridade, origem habitual);
a classe Nice só delimita a busca. A matriz classe × classe que o pipeline
usava considera "afins" 626 dos 990 pares de classes distintas — na prática
não filtra (ex.: JOPITAM massas × JOPITAM transporte de cargas saía ALTA
porque 30 × 39 = 0,60).

Uma tabela item × item da Nice teria ~10 mil × 10 mil células. Em vez disso,
cada especificação é ligada a um pequeno conjunto de mercados
(app/data/mercados.csv: ~50 mercados com os termos que os identificam) e uma
tabela compacta diz quanto cada par de mercados se relaciona
(app/data/afinidade_mercados.csv, com o critério de cada linha). Mesma
mercado = 0,95. Par não listado = 0.

Classe 35: item de comércio ("comércio de roupas", "loja de calçados",
"farmácia") herda o mercado do objeto vendido; item de serviço ("marketing",
"consultoria em gestão") é sempre servicos_empresariais — o objeto citado
("publicidade de televisão", "marketing de software") não é o mercado.

Só se decide pela especificação quando as duas são legíveis: pelo menos
metade dos itens de cada uma foi reconhecida. Caso contrário o pipeline
volta para a matriz de classes, como antes.
"""
from __future__ import annotations

import csv
import os
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from ..config import DATA_DIR

# Cobertura mínima (fração de itens reconhecidos) para confiar no perfil.
COBERTURA_MINIMA = 0.5


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9;]+", " ", t)
    return re.sub(r" +", " ", t).strip()


# ---------------------------------------------------------------------------
# Carregamento
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Termo:
    palavras: tuple[tuple[str, bool], ...]  # (texto, é prefixo)
    mercados: frozenset[str]
    letras: int


def _casa_palavra(palavra: str, alvo: str, prefixo: bool, ultima: bool) -> bool:
    if prefixo:
        return palavra.startswith(alvo)
    return palavra == alvo or (ultima and palavra == alvo + "s")


@lru_cache(maxsize=1)
def _lexico() -> tuple[dict[str, list[_Termo]], dict[str, list[_Termo]], dict[str, str]]:
    """Índice dos termos pela primeira palavra: exata (dict) ou prefixo
    (dict por prefixo). Casar um item é O(palavras × candidatos), sem regex
    gigante."""
    path = os.path.join(DATA_DIR, "mercados.csv")
    termo_merc: dict[str, set[str]] = {}
    descricoes: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            merc = row["mercado"].strip()
            descricoes[merc] = row.get("descricao", "").strip()
            for termo in row["termos"].split("|"):
                palavras = []
                for w in termo.split():
                    estrela = w.endswith("*")
                    w = _norm(w.rstrip("*")).replace(" ", "")
                    if w:
                        palavras.append(w + ("*" if estrela else ""))
                termo = " ".join(palavras)
                if termo:
                    termo_merc.setdefault(termo, set()).add(merc)
    exatos: dict[str, list[_Termo]] = {}
    prefixos: dict[str, list[_Termo]] = {}
    for termo, mercs in termo_merc.items():
        pals = tuple((w.rstrip("*"), w.endswith("*")) for w in termo.split())
        t = _Termo(pals, frozenset(mercs), len(termo.replace("*", "").replace(" ", "")))
        primeira, eh_prefixo = pals[0]
        (prefixos if eh_prefixo else exatos).setdefault(primeira, []).append(t)
    return exatos, prefixos, descricoes


@lru_cache(maxsize=1)
def _tabela_afinidade() -> tuple[dict[tuple[str, str], float], dict[str, float]]:
    path = os.path.join(DATA_DIR, "afinidade_mercados.csv")
    pares: dict[tuple[str, str], float] = {}
    curinga: dict[str, float] = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            a, b = row["mercado_a"].strip(), row["mercado_b"].strip()
            v = float(row["afinidade"])
            if b == "*":
                curinga[a] = v
            elif a == "*":
                curinga[b] = v
            else:
                pares[(a, b)] = pares[(b, a)] = v
    return pares, curinga


def descricao_mercado(mercado: str) -> str:
    return _lexico()[2].get(mercado, mercado)


# ---------------------------------------------------------------------------
# Especificação → mercados
# ---------------------------------------------------------------------------

_RE_EXCETO = re.compile(r"\b(exceto|excluindo|excluidos?|nao incluind\w*|salvo)\b.*$")
_RE_CANAL = re.compile(
    r"\b(?:atraves|por meio|por intermedio|por|pela|pelo|via|em)\s+(?:de\s+|da\s+|do\s+)?"
    r"(?:qualquer meio|um\s+|uma\s+|a\s+|o\s+|da\s+|do\s+|de\s+)?"
    r"(?:websites?|sites?|internet|rede mundial de computadores|redes? de computadores|"
    r"redes sociais|aplicativos?|plataformas? digita\w*|plataformas?|meios? eletronicos?|"
    r"televisao|radio|telefone|catalogos?|ambientes? virtua\w*)\b"
)
_RE_CANAL_2 = re.compile(r"\b(?:on line|online|nao baixave\w*|baixave\w*)\b")
_RE_PREFIXO_SERVICO = re.compile(
    r"^(?:(?:prestacao de )?servicos? de |atividades? de |assessoria consultoria e informacao (?:em|sobre|no|na) )+"
)
_CABECAS_VENDA = frozenset({
    "comercio", "comercializacao", "venda", "vendas", "revenda", "loja", "lojas",
    "varejo", "varejista", "atacado", "atacadista", "distribuicao", "distribuidora",
    "importacao", "exportacao", "importadora", "exportadora", "supermercado",
    "supermercados", "hipermercado", "mercearia", "emporio", "quitanda", "hortifruti",
    "farmacia", "farmacias", "drogaria", "drogarias", "livraria", "livrarias",
    "papelaria", "papelarias", "padaria", "padarias", "acougue", "adega", "tabacaria",
    "otica", "floricultura", "boutique", "perfumaria", "joalheria", "magazine",
    "bazar", "sacolao", "concessionaria", "revendedora", "e", "ecommerce",
})
_RE_VENDA_INTERNA = re.compile(r"\b(?:comercio|venda|vendas|revenda|comercializacao|compra e venda) (?:a varejo |no varejo |por atacado )?de\b")


def _eh_item_de_venda(item: str) -> bool:
    nucleo = _RE_PREFIXO_SERVICO.sub("", item).strip()
    primeira = nucleo.split(" ", 1)[0] if nucleo else ""
    if primeira == "e":  # "e-commerce" normalizado
        return nucleo.startswith("e commerce")
    if primeira in _CABECAS_VENDA or nucleo.startswith("representacao comercial"):
        return True
    return bool(_RE_VENDA_INTERNA.search(nucleo))


def _mercados_texto(texto: str) -> set[str]:
    """Varre as palavras da esquerda para a direita; em cada posição fica a
    expressão mais específica que casa (mais palavras, depois mais letras),
    que consome as palavras: "hospedagem de sites" vence "hospedagem";
    "medicamentos" casa "medicament*" e não "medic*"."""
    exatos, prefixos, _ = _lexico()
    palavras = texto.split()
    achados: set[str] = set()
    i, n = 0, len(palavras)
    while i < n:
        w = palavras[i]
        candidatos = list(exatos.get(w, ()))
        if w.endswith("s"):
            candidatos += exatos.get(w[:-1], ())
        for k in range(1, len(w) + 1):
            candidatos += prefixos.get(w[:k], ())
        melhor = None
        for t in candidatos:
            m = len(t.palavras)
            if i + m > n:
                continue
            if all(_casa_palavra(palavras[i + j], alvo, pre, j == m - 1)
                   for j, (alvo, pre) in enumerate(t.palavras)):
                if melhor is None or (m, t.letras) > (len(melhor.palavras), melhor.letras):
                    melhor = t
        if melhor is None:
            i += 1
        else:
            achados |= melhor.mercados
            i += len(melhor.palavras)
    return achados


@dataclass(frozen=True)
class PerfilEspecificacao:
    mercados: frozenset[str]
    itens: int
    reconhecidos: int

    @property
    def cobertura(self) -> float:
        return self.reconhecidos / self.itens if self.itens else 0.0

    @property
    def confiavel(self) -> bool:
        return bool(self.mercados) and self.cobertura >= COBERTURA_MINIMA


@lru_cache(maxsize=65536)
def perfil_especificacao(spec: str, ncl: int) -> PerfilEspecificacao:
    mercados: set[str] = set()
    itens = reconhecidos = 0
    for bruto in _norm(spec).split(";"):
        item = _RE_EXCETO.sub("", bruto.strip()).strip()
        if len(item) < 3:
            continue
        itens += 1
        item = _RE_CANAL.sub(" ", item)
        item = _RE_CANAL_2.sub(" ", item)
        if ncl == 35 and not _eh_item_de_venda(item):
            # Serviço da 35 só conta como lido se alguma expressão do léxico
            # casar: "(sem XML RPI)" ou texto sem sentido não é especificação.
            if not _mercados_texto(item):
                continue
            achados = {"servicos_empresariais"}
        else:
            achados = _mercados_texto(item)
            if not achados and ncl == 35:
                # Comércio sem objeto legível ("comercialização de produtos sob
                # contrato de franquia"): mercado fraco, e o item não conta
                # como lido — não sustenta um "sem afinidade".
                mercados.add("varejo_geral")
                continue
        if achados:
            reconhecidos += 1
            mercados |= achados
    return PerfilEspecificacao(frozenset(mercados), itens, reconhecidos)


# Desconto para a evidência que vem do nome da marca (indireta).
FATOR_NOME = 0.85


@lru_cache(maxsize=65536)
def mercados_nome(nome: str) -> frozenset[str]:
    """Mercados revelados pelo próprio nome ("PORTO BURGER", "I.DEAL
    HOSPEDAGEM E GESTÃO DE IMÓVEIS", "ENCANTO SHOES"). Marca de franquia na
    classe 35 costuma ter especificação-padrão ("gestão de negócios;
    franchising") e o mercado real só aparece no nome."""
    return frozenset(_mercados_texto(_norm(nome).replace(";", " ")) - {"varejo_geral"})


# ---------------------------------------------------------------------------
# Afinidade
# ---------------------------------------------------------------------------

def afinidade_entre_mercados(a: str, b: str) -> float:
    if a == b:
        return 0.95
    pares, curinga = _tabela_afinidade()
    if (a, b) in pares:
        return pares[(a, b)]
    return max(curinga.get(a, 0.0), curinga.get(b, 0.0)) if (a in curinga or b in curinga) else 0.0


@dataclass(frozen=True)
class AfinidadeMercado:
    afinidade: float
    confiavel: bool
    mercados_a: frozenset[str]
    mercados_b: frozenset[str]
    par: tuple[str, str] | None  # par de mercados que deu a afinidade máxima


def _melhor(ma, mb, fator: float = 1.0):
    melhor, par = 0.0, None
    for x in ma:
        for y in mb:
            v = afinidade_entre_mercados(x, y) * fator
            if v > melhor:
                melhor, par = v, (x, y)
    return melhor, par


def afinidade_especificacao(
    spec_a: str, ncl_a: int, spec_b: str, ncl_b: int,
    nome_a: str = "", nome_b: str = "",
) -> AfinidadeMercado:
    """Afinidade = melhor par entre os mercados das especificações. O nome de
    cada marca entra como indício do mercado dela, comparado com a
    especificação da OUTRA (nunca nome × nome: num par de nomes idênticos,
    isso daria afinidade sempre)."""
    pa = perfil_especificacao(spec_a or "", int(ncl_a or 0))
    pb = perfil_especificacao(spec_b or "", int(ncl_b or 0))
    melhor, par = _melhor(pa.mercados, pb.mercados)
    na, nb = mercados_nome(nome_a or ""), mercados_nome(nome_b or "")
    for v, p in (_melhor(na, pb.mercados, FATOR_NOME), _melhor(pa.mercados, nb, FATOR_NOME)):
        if v > melhor:
            melhor, par = v, p
    return AfinidadeMercado(
        melhor, pa.confiavel and pb.confiavel,
        pa.mercados | na, pb.mercados | nb, par,
    )


def descrever(af: AfinidadeMercado) -> str:
    """Texto curto para auditoria: 'alimentos × logistica_cargas (0.30)'."""
    if af.par:
        return f"{af.par[0]} × {af.par[1]} ({af.afinidade:.2f})"
    a = ", ".join(sorted(af.mercados_a)) or "?"
    b = ", ".join(sorted(af.mercados_b)) or "?"
    return f"{a} × {b} (sem relação)"
