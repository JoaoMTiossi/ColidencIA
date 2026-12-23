"""
Portão de resíduo — descarta o par cujo ÚNICO ponto em comum é termo fraco.

Base jurídica (Manual de Marcas do INPI, 5.9.9 e 5.11.3; prática comum CP5
da rede europeia): o termo genérico, descritivo, que nomeia o próprio produto
ou serviço, a nacionalidade e o topônimo muito usado não são apagados do
cotejo, mas sozinhos não sustentam colidência. Quando duas marcas só
coincidem nesses termos, decide o RESTANTE ("resíduo") de cada uma:

    AÇAÍ DO ZÉ      × AÇAÍ DO JOÃO        → descarta (resíduos ZÉ × JOÃO)
    BRASIL TELECOM  × OI TELECOM          → descarta (exemplo do Manual)
    AÇAÍ DO ZÉ      × ZÉ DO AÇAÍ          → mantém  (mesmos elementos)
    BRASIL TELECOM  × CLARO BRASIL TELECOM→ mantém  (reprodução do conjunto)
    MAX BRASIL      × MAXXI BRAZIL        → mantém  (conjuntos quase iguais)

O que conta como fraco aqui é DELIBERADAMENTE estreito:
  * termo que nomeia o produto/estabelecimento — COMPLEMENTOS_DESCRITIVOS,
    lista curta de produtos e palavras ligadas à especificação do par por
    flexão/derivação (PIZZA → PIZZARIA, ODONTO → ODONTOLÓGICOS);
  * nacionalidade (BRASIL, NACIONAL) e nome de UF/capital (frase inteira).
Laudatórios desgastados (MEGA, TOP, MAX, KING, IMPÉRIO, PRIME...) NÃO são
fracos no portão: o gold set do escritório trata "MEGA × MEGA" e "TOP × TOP
SENSE" como vigilância (nível VIGIAR), e eles continuam saindo assim.

A comparação de tokens usa uma fonética que PRESERVA vogais. O Metaphone do
projeto reduz palavras curtas ao esqueleto consonantal (AYRO = ARIA = "AR";
NICHO = NEXIA = "NX"), e em dados reais da RPI isso gerava milhares de
alertas sem sentido. A fonética de busca da C2 não é alterada.

Validação (23/12/2026, ver reports/): gold set 373/375 positivos mantidos;
conjunto de uso comum com 17/29 negativos corretos (antes 1/29); em 1.200
marcas da RPI 2919 × RPI 2920, 68% dos alertas removidos e, em 115 removidos
julgados às cegas, nenhuma colidência real.
"""
from __future__ import annotations

import re
from functools import lru_cache

from rapidfuzz.distance import JaroWinkler, Levenshtein

from ..config import (
    COMPLEMENTOS_DESCRITIVOS,
    ELEMENTOS_DESGASTADOS,
    PORTAO_RESIDUO_TAU,
)
from ..utils.normalizacao import normalizar_base as _n

# ---------------------------------------------------------------------------
# Vocabulários
# ---------------------------------------------------------------------------

# Palavras funcionais (artigos, preposições, pronomes) — frequentes em
# slogans ("PARA QUE TU NÃO BANCA") e sem valor distintivo.
_ARTIGOS: frozenset[str] = frozenset(_n(t) for t in (
    "de do da dos das d e a o os as em no na nos nas um uma the of and & y el los las del di du des "
    "para pra pro por com sem que se sua seu suas seus meu minha nosso nossa voce tu eu ele ela "
    "esse essa este esta isso isto mais muito muita nao sim ja so ate desde sobre entre como "
    "your my our we you"
).split())

# Forma societária e termos de atividade genérica: fora do cotejo de resíduo,
# mas contam na verificação de "reprodução do conjunto" (COURO & CIA).
_STOP: frozenset[str] = _ARTIGOS | frozenset(_n(t) for t in (
    "ltda me epp eireli sa s/a cia companhia comercio comercial industria servicos servico "
    "distribuidora distribuicao importacao exportacao imports import export produtos empresa"
).split())

_LAUDATORIOS: frozenset[str] = frozenset(_n(t) for t in ELEMENTOS_DESGASTADOS)

# Nomes de produto/estabelecimento que não estão em COMPLEMENTOS_DESCRITIVOS.
_PRODUTO_EXTRA: frozenset[str] = frozenset(_n(t) for t in (
    "pizza pizzas burger burguer hamburguer hamburger sushi temaki pastel pasteis lanche lanches salgado "
    "doce coffee cafe cafes beer cerveja chopp chope pet pets barber barbershop odontologica odontologico "
    "dentista dentistas sorveteria acaiteria tapioca crepe crepes marmita marmitas espetinho espetinhos "
    "churrasco grill steakhouse bistro boteco padaria panificadora confeitaria doceria brigaderia "
    "cosmeticos estetica salao cabeleireiro beleza moda fashion modas"
).split())

# Palavras que estão nas DUAS listas do projeto (desgastados e complementos):
# as que nomeiam estabelecimento ou setor são fracas aqui; LIFE, PLUS,
# EXPRESS e CASA continuam laudatórias (o gold set depende delas).
_SETOR_NAS_DUAS: frozenset[str] = frozenset(_n(t) for t in (
    "cafe centro clinica construcao contabil digital energia grupo juridico logistica market "
    "medica medico odonto online rede saude shop sistemas software store studio tech tecnologia"
).split())

_FRACO_FIXO: frozenset[str] = (
    (frozenset(_n(t) for t in COMPLEMENTOS_DESCRITIVOS) - _LAUDATORIOS)
    | _PRODUTO_EXTRA
    | _SETOR_NAS_DUAS
)

_NACIONALIDADE: frozenset[str] = frozenset({
    "brasil", "brazil", "brasileiro", "brasileira", "brasileiros", "brasileiras", "nacional",
})

# UFs e capitais — tratados como frase inteira (PORTO sozinho não é fraco;
# PORTO ALEGRE é). Topônimo de um só titular continua distintivo (Manual:
# FACULDADE × ESCOLA DE PINDAMONHANGABA colidem).
_TOPONIMOS: tuple[str, ...] = tuple(sorted({_n(f) for f in (
    "rio de janeiro", "sao paulo", "minas gerais", "espirito santo", "rio grande do sul",
    "rio grande do norte", "santa catarina", "mato grosso do sul", "mato grosso", "distrito federal",
    "porto alegre", "belo horizonte", "campo grande", "joao pessoa", "bahia", "parana", "pernambuco",
    "ceara", "goias", "amazonas", "maranhao", "piaui", "alagoas", "sergipe", "paraiba", "tocantins",
    "rondonia", "roraima", "amapa", "brasilia", "salvador", "fortaleza", "recife", "belem", "manaus",
    "curitiba", "goiania", "florianopolis", "teresina", "cuiaba", "maceio", "aracaju", "macapa",
)}, key=len, reverse=True))

# Sufixos que ligam um token à palavra da especificação (PIZZA → PIZZARIA,
# AÇAÍ → AÇAITERIA, ODONTO → ODONTOLÓGICOS). Prefixo puro não basta: TEMPO
# não nomeia "acomodações TEMPOrárias".
_SUFIXOS: frozenset[str] = frozenset((
    "s", "es", "ria", "aria", "eria", "teria", "eiro", "eira", "eiros", "eiras", "ista", "istas",
    "ia", "ias", "ico", "icos", "ica", "icas", "logia", "logico", "logicos", "logica", "logicas",
    "al", "ais", "ada", "adas", "ado", "ados", "agem", "ura", "inha", "inho", "inhas", "inhos",
))

# Quantos tokens do início de cada marca contam como elemento dominante.
_K_DOMINANTE = 2

# ---------------------------------------------------------------------------
# Fonética com vogais
# ---------------------------------------------------------------------------

_REGRAS_FONETICAS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(p), r) for p, r in (
        (r"ph", "f"), (r"th", "t"), (r"sh", "x"), (r"ch", "x"), (r"lh", "li"), (r"nh", "ni"),
        (r"qu([ei])", r"k\1"), (r"gu([ei])", r"g\1"), (r"q", "k"), (r"c([ei])", r"s\1"), (r"c", "k"),
        (r"ss", "s"), (r"sc([ei])", r"s\1"), (r"xc([ei])", r"s\1"),
        (r"(?<=[aeiou])s(?=[aeiou])", "z"), (r"g([ei])", r"j\1"),
        (r"y", "i"), (r"w", "v"), (r"h", ""), (r"(?<=[aeiou])l(?=[^aeiou]|$)", "u"),
        (r"([a-z])\1+", r"\1"), (r"m$", "n"), (r"am$", "ao"),
        (r"^ex(?=[aeiou])", "ez"), (r"k", "c"),
    )
)


@lru_cache(maxsize=65536)
def transcrever(token: str) -> str:
    """Transcrição fonética PT-BR que mantém as vogais (PHATO → "fato",
    ESSE/EZZE → "eze", KASAFLEX → "cazaflex")."""
    t = token.lower()
    for padrao, troca in _REGRAS_FONETICAS:
        t = padrao.sub(troca, t)
    return t


@lru_cache(maxsize=262144)
def similaridade_token(a: str, b: str) -> float:
    """Similaridade entre dois tokens normalizados, em [0, 1].

    * Até 3 letras: só igualdade, mesma transcrição (COR × KOR) ou uma letra
      a mais/a menos (UNO × UNIO, BET × BETO, MAX × MAXI). Troca de letra em
      palavra curta muda a palavra (BAR × MAR × CAR).
    * Demais: máximo entre Jaro-Winkler ortográfico, Jaro-Winkler sobre a
      transcrição e Levenshtein normalizado sobre a transcrição — este só
      quando os comprimentos são parecidos.
    """
    if a == b:
        return 1.0
    if min(len(a), len(b)) <= 3:
        if transcrever(a) == transcrever(b):
            return 0.9
        if abs(len(a) - len(b)) == 1 and Levenshtein.distance(a, b) == 1:
            return 0.85
        return 0.0
    orto = JaroWinkler.similarity(a, b)
    if min(len(a), len(b)) / max(len(a), len(b)) < 0.6:
        return orto
    ta, tb = transcrever(a), transcrever(b)
    lev = 1.0 - Levenshtein.distance(ta, tb) / max(len(ta), len(tb), 1)
    return max(orto, JaroWinkler.similarity(ta, tb), lev)


# ---------------------------------------------------------------------------
# Tokens e fraqueza
# ---------------------------------------------------------------------------

def tokens_marca(nome: str, remover: frozenset[str] = _STOP) -> list[str]:
    """Tokens normalizados da marca, na ordem, sem as palavras de `remover`.

    Letras soltas consecutivas viram sigla (S.O.S. → "sos"); nomes de UF e
    capital viram um token único "<topo:...>"; números puros saem.
    """
    s = " " + _n(nome or "") + " "
    for frase in _TOPONIMOS:
        s = s.replace(" " + frase + " ", " <topo:" + frase.replace(" ", "_") + "> ")
    saida: list[str] = []
    sigla = ""
    for t in s.split():
        if len(t) == 1 and t.isalpha():
            sigla += t
            continue
        if sigla:
            if len(sigla) >= 2:
                saida.append(sigla)
            sigla = ""
        if t not in remover and not t.isdigit():
            saida.append(t)
    if len(sigla) >= 2:
        saida.append(sigla)
    return saida


def palavras_especificacao(*pares_spec_marca: tuple[str, str]) -> frozenset[str]:
    """Palavras (≥ 3 letras) das especificações, sem o nome da própria marca —
    há especificações que repetem a marca ("camisetas MAX MUSIC BUSINESS")."""
    palavras: set[str] = set()
    for spec, marca in pares_spec_marca:
        s = " " + _n(spec or "") + " "
        m = _n(marca or "")
        if m:
            s = s.replace(" " + m + " ", " ")
        palavras.update(t for t in s.split() if len(t) >= 3)
    return frozenset(palavras)


def vinculo_especificacao(token: str, palavras: frozenset[str]) -> bool:
    """True se o token nomeia algo da especificação (igual, ou mesmo radical
    com sufixo de flexão/derivação)."""
    if len(token) < 3:
        return False
    if len(token) > 4 and token.endswith("s") and vinculo_especificacao(token[:-1], palavras):
        return True
    for w in palavras:
        if w == token:
            return True
        if len(token) >= 4 and w.startswith(token) and w[len(token):] in _SUFIXOS:
            return True
        if len(w) >= 4 and token.startswith(w) and token[len(w):] in _SUFIXOS:
            return True
        if (len(token) >= 5 and token[-1] in "aeo" and w.startswith(token[:-1])
                and w[len(token) - 1:] in _SUFIXOS):
            return True
    return False


def token_fraco(token: str, palavras_spec: frozenset[str]) -> bool:
    """Fraco no portão = topônimo/nacionalidade, termo ligado à especificação
    ou nome de produto/estabelecimento. Laudatório NÃO é fraco aqui."""
    if token.startswith("<topo:") or token in _NACIONALIDADE:
        return True
    if vinculo_especificacao(token, palavras_spec):
        return True
    return token in _FRACO_FIXO


# ---------------------------------------------------------------------------
# Exceções: o conjunto é reproduzido ou quase igual
# ---------------------------------------------------------------------------

def _conjunto_reproduzido(ta: list[str], tb: list[str], tau: float = 0.88) -> bool:
    """Todos os tokens da marca menor aparecem, com grafia/som próximos, na
    maior — reprodução no todo ou com acréscimo (ETIMERT × ETIMERT PLUS;
    COURO & CIA × COMENDADOR COURO & CIA; PUB × PUB COMUNICAÇÃO VISUAL)."""
    menor, maior = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if not menor or (len(menor) == 1 and len(menor[0]) < 3):
        return False
    return all(max(similaridade_token(x, y) for y in maior) >= tau for x in menor)


def _conjuntos_alinhados(ta: list[str], tb: list[str], tau: float = 0.85) -> bool:
    """Cada token de cada lado tem par próximo do outro lado, em qualquer
    ordem (KING AÇAÍ × AÇAÍ KING; MAX BRASIL × MAXXI BRAZIL)."""
    if not ta or not tb:
        return False
    return (all(max(similaridade_token(x, y) for y in tb) >= tau for x in ta)
            and all(max(similaridade_token(x, y) for x in ta) >= tau for y in tb))


def _grafia_unida(ta: list[str], tb: list[str], eh_fraco, tau: float = 0.88) -> bool:
    """Grafia unida × separada: dois tokens adjacentes de um lado, unidos,
    contra um token do outro (KASAFLEX × CASA FLEX; RIOBRANCO × RIO BRANCO;
    LALUNART × LA LUNA). Ignora janelas só de termos fracos e alvos fracos,
    para "PIZZARIA DO ZÉ" não casar com "PIZZARIA"."""
    for xs, ys in ((ta, tb), (tb, ta)):
        for i in range(len(xs) - 1):
            if eh_fraco(xs[i]) and eh_fraco(xs[i + 1]):
                continue
            junto = xs[i] + xs[i + 1]
            for y in ys:
                if eh_fraco(y):
                    continue
                if 0.7 <= len(junto) / max(len(y), 1) <= 1.43 and similaridade_token(junto, y) >= tau:
                    return True
    return False


# ---------------------------------------------------------------------------
# Decisão
# ---------------------------------------------------------------------------

def avaliar_portao(par: dict, tau: float | None = None) -> tuple[bool, str]:
    """Decide se o par alertado continua no relatório.

    Retorna (mantem, motivo). `motivo` é legível e vai para a auditoria dos
    pares removidos.
    """
    tau = PORTAO_RESIDUO_TAU if tau is None else tau
    marca_a = par.get("marca_base") or ""
    marca_b = par.get("marca_rpi") or ""
    spec = palavras_especificacao(
        (par.get("spec_base") or "", marca_a),
        (par.get("spec_rpi") or "", marca_b),
    )

    ta, tb = tokens_marca(marca_a), tokens_marca(marca_b)
    ca, cb = tokens_marca(marca_a, _ARTIGOS), tokens_marca(marca_b, _ARTIGOS)

    def eh_fraco(t: str) -> bool:
        return t in _STOP or token_fraco(t, spec)

    if _conjuntos_alinhados(ta, tb) or _conjunto_reproduzido(ca, cb) or _grafia_unida(ca, cb, eh_fraco):
        return True, "conjunto reproduzido ou alinhado"

    da = [t for t in ta if not token_fraco(t, spec)]
    db = [t for t in tb if not token_fraco(t, spec)]
    if not da and not db:
        return False, "só termos fracos (produto, nacionalidade, UF) e conjuntos diferentes"
    if not da or not db:
        return False, "coincidência só em termo fraco (produto, nacionalidade, UF)"

    # O par casado precisa envolver o elemento dominante (um dos primeiros
    # tokens) de pelo menos uma das marcas: palavra secundária perdida num
    # slogan longo não sustenta colidência.
    dom_a, dom_b = da[:_K_DOMINANTE], db[:_K_DOMINANTE]
    md = max(
        [similaridade_token(x, y) for x in dom_a for y in db]
        + [similaridade_token(x, y) for x in da for y in dom_b]
    )
    if md < tau:
        return False, f"elementos distintivos diferentes (similaridade {md:.2f})"
    return True, f"elemento distintivo semelhante (similaridade {md:.2f})"
