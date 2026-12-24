"""
rpi_lib — parser em streaming do XML da RPI (seção de marcas) e extratores de texto.

Lê TODOS os despachos de cada <processo>. Não confia no arquivo: lxml sem DTD,
sem entidades externas, sem rede.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from datetime import date, datetime

from lxml import etree

# ---------------------------------------------------------------------------
# Normalização
# ---------------------------------------------------------------------------
_WS = re.compile(r"\s+")


def clean(s: str | None) -> str | None:
    if s is None:
        return None
    s = _WS.sub(" ", s).strip()
    return s or None


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def tokens(s: str | None) -> list[str]:
    """minúsculas, sem acento, só letras e dígitos (todas as palavras, inclusive de 1 caractere)."""
    if not s:
        return []
    return [t for t in _NON_ALNUM.split(strip_accents(s).lower()) if t]


def norm_expr(s: str | None) -> str | None:
    t = tokens(s)
    return " ".join(t) if t else None


_SUFIXOS = {
    "ltda", "me", "epp", "eireli", "sa", "s", "a", "cia", "ltd", "inc", "llc", "gmbh", "co",
    "limited", "corp", "corporation", "ag", "srl", "spa", "bv", "nv", "plc", "mei", "unipessoal",
    "kg", "sas", "sarl", "pte", "pty", "ab", "oy", "as", "kk", "slu", "sl", "lda", "e", "the",
}


def norm_titular(s: str | None) -> str | None:
    """Nome do titular normalizado: sem acento, minúsculas, sem pontuação, sem sufixos societários
    e sem sequências numéricas longas (CPF/CNPJ de MEI)."""
    if not s:
        return None
    s = strip_accents(s).lower()
    s = re.sub(r"(?<=\d)[./-](?=\d)", "", s)  # 59.576.881 -> 59576881
    toks = [t for t in _NON_ALNUM.split(s) if t]
    toks = [t for t in toks if not (t.isdigit() and len(t) >= 6)]
    while toks and toks[-1] in _SUFIXOS:
        toks.pop()
    return " ".join(toks) or None


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.strptime(s.strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Impressão digital do formato
# ---------------------------------------------------------------------------
# Caminhos (tag e atributos) observados em RM2919/RM2920 — referência para detectar mudança.
TAGS_CRITICAS = {"revista", "processo", "despachos", "despacho", "titulares", "titular", "marca", "nome",
                 "lista-classe-nice", "classe-nice", "especificacao"}
ATTRS_CRITICOS = {("revista", "numero"), ("revista", "data"), ("processo", "numero"), ("despacho", "codigo"),
                  ("despacho", "nome"), ("titular", "nome-razao-social"), ("classe-nice", "codigo"),
                  ("marca", "apresentacao")}


def _txt(el) -> str | None:
    if el is None:
        return None
    return clean("".join(el.itertext()))


# ---------------------------------------------------------------------------
# Parser em streaming
# ---------------------------------------------------------------------------
def iter_publicacoes(xml_path: str, stats: dict):
    """Gera uma linha (dict) por (processo, despacho, classe-nice). Preenche `stats`."""
    tag_count: Counter = Counter()
    attr_seen: set = set()
    desp_count: Counter = Counter()
    desp_nome: dict = {}
    stats.update(rpi=None, data_rpi=None, n_processos=0, n_linhas=0)
    parser_kw = dict(events=("start", "end"), resolve_entities=False, load_dtd=False,
                     no_network=True, huge_tree=False, remove_comments=True, remove_pis=True)
    rpi = None
    data_rpi = None
    depth_in_proc = 0
    for ev, el in etree.iterparse(xml_path, **parser_kw):
        if ev == "start":
            tag_count[el.tag] += 1
            for a in el.attrib:
                attr_seen.add((el.tag, a))
            if el.tag == "revista":
                rpi = int(el.get("numero"))
                data_rpi = parse_date(el.get("data"))
                stats["rpi"], stats["data_rpi"] = rpi, data_rpi
            continue
        # ev == end
        if el.tag != "processo":
            continue
        if el.getparent() is None or el.getparent().tag != "revista":
            continue  # processo aninhado (não esperado) — ignora; contado em tag_count
        stats["n_processos"] += 1
        yield from _linhas_processo(el, rpi, data_rpi, desp_count, desp_nome)
        el.clear(keep_tail=False)
        par = el.getparent()
        while el.getprevious() is not None:
            del par[0]
    stats["tag_count"] = dict(tag_count)
    stats["attr_seen"] = sorted(f"{t}@{a}" for t, a in attr_seen)
    stats["despachos"] = dict(desp_count)
    stats["despacho_nomes"] = desp_nome


def _linhas_processo(p, rpi, data_rpi, desp_count, desp_nome):
    numero = clean(p.get("numero"))
    base = {
        "rpi": rpi,
        "data_rpi": data_rpi,
        "processo": numero,
        "data_deposito": parse_date(p.get("data-deposito")),
        "data_concessao": parse_date(p.get("data-concessao")),
        "data_vigencia": parse_date(p.get("data-vigencia")),
    }
    m = p.find("marca")
    if m is not None:
        base["marca"] = _txt(m.find("nome"))
        base["apresentacao"] = clean(m.get("apresentacao"))
        base["natureza"] = clean(m.get("natureza"))
    else:
        base["marca"] = base["apresentacao"] = base["natureza"] = None
    base["tem_elemento_marca"] = m is not None

    tits = p.findall("titulares/titular")
    if tits:
        t0 = tits[0]
        base["titular"] = clean(t0.get("nome-razao-social"))
        base["titular_uf"] = clean(t0.get("uf"))
        base["titular_pais"] = clean(t0.get("pais"))
        outros = [clean(t.get("nome-razao-social")) for t in tits[1:]]
        base["titulares_outros"] = " | ".join(o for o in outros if o) or None
    else:
        base["titular"] = base["titular_uf"] = base["titular_pais"] = base["titulares_outros"] = None
    base["procurador"] = _txt(p.find("procurador"))
    base["apostila"] = _txt(p.find("apostila"))
    sob = [(clean(s.get("processo")), clean(s.get("marca"))) for s in p.findall("sobrestadores/sobrestador")]
    base["sobrestadores"] = " | ".join(f"{a or ''}:{b or ''}" for a, b in sob) or None
    vienna = [clean(v.get("codigo")) for v in p.findall("classes-vienna/classe-vienna")]
    base["classes_vienna"] = ";".join(v for v in vienna if v) or None
    madri = p.find("dados-de-madri")
    base["madri_inscricao"] = clean(madri.get("numero-inscricao-internacional")) if madri is not None else None
    cn = p.find("classe-nacional")
    if cn is not None:
        subs = [clean(s.get("codigo")) for s in cn.findall("sub-classes-nacional/sub-classe-nacional")]
        base["classe_nacional"] = (clean(cn.get("codigo")) or "") + ((":" + ",".join(s for s in subs if s)) if subs else "")
        spec_nac = _txt(cn.find("especificacao"))
    else:
        base["classe_nacional"] = None
        spec_nac = None

    classes = []
    for c in p.findall("lista-classe-nice/classe-nice"):
        cod = clean(c.get("codigo"))
        try:
            ncl = int(cod) if cod is not None else None
        except ValueError:
            ncl = None
        classes.append({
            "ncl": ncl,
            "ncl_codigo_original": cod,
            "especificacao": _txt(c.find("especificacao")),
            "traducao_especificacao": _txt(c.find("traducao-especificacao")),
            "ncl_status": _txt(c.find("status")),
        })
    if not classes:
        classes = [{"ncl": None, "ncl_codigo_original": None, "especificacao": spec_nac,
                    "traducao_especificacao": None, "ncl_status": None}]
    n_classes = len(classes)

    desps = p.findall("despachos/despacho")
    if not desps:
        desps = [None]
    for seq, d in enumerate(desps):
        if d is not None:
            cod = clean(d.get("codigo"))
            nome = clean(d.get("nome"))
            desp_count[cod] += 1
            desp_nome.setdefault(cod, nome)
            texto = _txt(d.find("texto-complementar"))
            sobt = _txt(d.find("texto-sobrestamento"))
            proto = d.find("protocolo")
        else:
            cod = nome = texto = sobt = None
            proto = None
        drow = dict(base)
        drow.update(despacho_seq=seq, n_despachos=len(desps), despacho_codigo=cod, despacho_nome=nome,
                    texto_complementar=texto, texto_sobrestamento=sobt)
        if proto is not None:
            req = proto.find("requerente")
            drow.update(
                protocolo_numero=clean(proto.get("numero")),
                protocolo_data=parse_date(proto.get("data")),
                protocolo_servico=clean(proto.get("codigoServico")),
                protocolo_requerente=clean(req.get("nome-razao-social")) if req is not None else None,
                protocolo_requerente_pais=clean(req.get("pais")) if req is not None else None,
                protocolo_requerente_uf=clean(req.get("uf")) if req is not None else None,
                protocolo_procurador=_txt(proto.find("procurador")),
            )
        else:
            drow.update(protocolo_numero=None, protocolo_data=None, protocolo_servico=None,
                        protocolo_requerente=None, protocolo_requerente_pais=None,
                        protocolo_requerente_uf=None, protocolo_procurador=None)
        for ci, c in enumerate(classes):
            row = dict(drow)
            row.update(c)
            row["classe_seq"] = ci
            row["n_classes"] = n_classes
            yield row


# ---------------------------------------------------------------------------
# Extração de fundamentos e citações no texto-complementar
# ---------------------------------------------------------------------------
_ROM = r"(?:XXIII|XXII|XXI|XX|XIX|XVIII|XVII|XVI|XV|XIV|XIII|XII|XI|X|IX|VIII|VII|VI|V|IV|III|II|I)"
RX_INCISO_DECL = re.compile(
    r"(?:incisos?|inc\.)\s*(" + _ROM + r"(?:\s*(?:,|e)\s*" + _ROM + r")*)\s+do\s+art(?:igo)?\.?\s*124", re.I)
RX_ART124_VIRG = re.compile(r"art(?:igo)?\.?\s*124\s*,\s*(?:inciso\s+)?(" + _ROM + r")\b", re.I)
RX_ROM_SPLIT = re.compile(_ROM)
RX_ARTIGOS = re.compile(r"\bart(?:igo)?s?\.?\s*(\d{3})\b", re.I)

# "Processo 919884253 (FOUND 4 U)" — nome pode ter 1 nível de parênteses ou ser vazio
RX_PROC_CIT = re.compile(r"[Pp]rocesso\s+(?:n[ºo°]\.?\s*)?(\d{9})\s*\(((?:[^()]|\([^()]*\))*)\)")
RX_NCL_MARK = re.compile(r"NCL\s*\(\s*\d+(?:-\d+)?\s*\)\s*(\d{1,2})\s*:")
RX_NUM9 = re.compile(r"(?<![\d.])(\d{9})(?![\d])")
XIX_INICIO = re.compile(r"A marca reproduz ou imita os seguintes registros de terceiros|"
                        r"Registros?\s+impeditivos?\s*:", re.I)
# dentro do trecho de impeditivas, aceita também "e 908790643 (DIAGNO)" sem a palavra Processo
IMPED_MARK = re.compile(r"A marca reproduz ou imita os seguintes registros de terceiros|registros?\s+impeditivos?|"
                        r"\breg\.\s*n|anterioridades?|com\s+fulcro\s+no\s+inciso\s+XIX", re.I)
RX_CIT_LISTA = re.compile(r"(?<![\d.])(\d{9})\s*\(((?:[^()]|\([^()]*\))*)\)")
CONSIG_INICIO = re.compile(r"Fica ainda consignada|consigna-se|consignam-se|ficam consignad[oa]s|consignad[oa]s? para eventual recurso", re.I)
ART_LEGAL = re.compile(r"Art\.?\s*12[45]\s*-\s*(?:Não são registráveis|A marca registrada)", re.I)
PROX_DECISAO = re.compile(r"(?:A marca (?:reproduz|é constitu|imita|contém|apresenta)|Fica ainda consignada|O requerente|"
                          r"Pedido de registro indeferido|As anterioridades)", re.I)
RX_NOME_PAR = r"\(((?:[^()]|\([^()]*\))*)\)"


def extrair_incisos(texto: str | None) -> list[str]:
    if not texto:
        return []
    out: list[str] = []
    for m in RX_INCISO_DECL.finditer(texto):
        for r in RX_ROM_SPLIT.findall(m.group(1).upper()):
            if r not in out:
                out.append(r)
    for m in RX_ART124_VIRG.finditer(texto):
        r = m.group(1).upper()
        if r not in out:
            out.append(r)
    return out


def extrair_artigos(texto: str | None) -> list[str]:
    if not texto:
        return []
    out: list[str] = []
    for a in RX_ARTIGOS.findall(texto):
        if a not in out:
            out.append(a)
    return out


def _nome_limpo(s: str | None) -> str | None:
    s = clean(s)
    if s and len(s) >= 3 and ((s[0] == s[-1] and s[0] in "?\"'") or (s[0] == "“" and s[-1] == "”")):
        s = clean(s[1:-1])
    if s and s.startswith("marca ") and len(s) > 6:  # "(marca LECOY)"
        s = clean(s[6:])
    if s:  # "ANIMA ? PAN 2019/850190001505" -> "ANIMA"
        s = clean(re.sub(r"\s*[?–-]\s*PAN\s+\d{4}/.*$", "", s)) or s
    return s


def _segmentos_legais(texto: str) -> list[tuple[int, int]]:
    """Intervalos com a transcrição da lei ("Art. 124 - Não são registráveis como marca: ...").
    Cada um termina onde começa uma nova frase de decisão, ou no fim do texto."""
    segs = []
    for m in ART_LEGAL.finditer(texto):
        prox = PROX_DECISAO.search(texto, m.end())
        segs.append((m.start(), prox.start() if prox else len(texto)))
    return segs


def _dentro(pos: int, segs) -> bool:
    return any(a <= pos < b for a, b in segs)


def extrair_citacoes(texto: str | None, processo_proprio: str | None = None) -> list[dict]:
    """Lista de citações {processo, nome, ncl_citacao, tipo} encontradas no texto.

    tipo:
      impeditiva   — lista após "A marca reproduz ou imita os seguintes registros..." (inciso XIX)
      consignada   — "Fica ainda consignada... anterioridades, ainda não decididas..."
      alto_renome  — art. 125
      outra        — qualquer outro "Processo N (NOME)" / "registro nº N" no texto
    Cada processo citado aparece uma vez por texto (a primeira classificação vale, na ordem acima).
    """
    if not texto:
        return []
    cits: list[dict] = []
    vistos: set = set()
    legais = _segmentos_legais(texto)

    def add(proc, nome, ncl, tipo):
        if not proc or proc == processo_proprio or proc in vistos:
            return
        vistos.add(proc)
        cits.append({"processo": proc, "nome": _nome_limpo(nome), "ncl_citacao": ncl, "tipo": tipo})

    xix_ini = [m.start() for m in XIX_INICIO.finditer(texto)]
    con_ini = [m.start() for m in CONSIG_INICIO.finditer(texto)]

    # trechos de consignadas (excluídos da busca de marcadores de impeditivas)
    cons_trechos = []
    for ci in con_ini:
        prox = PROX_DECISAO.search(texto, ci + 5)
        cons_trechos.append((ci, prox.start() if prox else len(texto)))

    # 1) impeditivas: de cada marcador ("A marca reproduz ou imita os seguintes registros",
    #    "Registros impeditivos", "anterioridade(s) do(s) registro(s)", "REG. Nº", "com fulcro no inciso XIX")
    #    até a transcrição legal / consignadas / fim. Todo número de 9 dígitos no trecho é citação.
    for mk in IMPED_MARK.finditer(texto):
        xi = mk.start()
        if _dentro(xi, legais) or _dentro(xi, cons_trechos):
            continue
        fim = min([len(texto)] + [a for a, b in legais if a > xi] + [c for c in con_ini if c > xi])
        trecho = texto[xi:fim]
        marcas_ncl = [(m.start(), int(m.group(1))) for m in RX_NCL_MARK.finditer(trecho)]
        for m in RX_NUM9.finditer(trecho):
            ncl = None
            for pos, c in marcas_ncl:
                if pos < m.start():
                    ncl = c
                else:
                    break
            depois = trecho[m.end(): m.end() + 250]
            mm = re.match(r"\s*" + RX_NOME_PAR, depois)
            nome = None
            if mm:
                nome = mm.group(1)
            else:
                mm = re.match(r"\s*[-–]\s*([^(),;?]+?)\s*(?:[),;?]|\.(?:\s|$)|$)", depois)
                if mm:
                    nome = mm.group(1)
            add(m.group(1), nome, ncl, "impeditiva")

    # 2) consignadas: de "Fica ainda consignada" até a próxima frase de decisão
    for ci in con_ini:
        prox = PROX_DECISAO.search(texto, ci + 5)
        fim = prox.start() if prox else len(texto)
        trecho = texto[ci:fim]
        ini = trecho.find(":")
        trecho = trecho[ini + 1:] if ini >= 0 else trecho
        for m in RX_NUM9.finditer(trecho):
            proc = m.group(1)
            resto = trecho[m.end(): m.end() + 200]
            antes = trecho[max(0, m.start() - 120): m.start()]
            nome = None
            mm = re.match(r"\s*" + RX_NOME_PAR, resto)
            if mm:
                nome = mm.group(1)
            else:
                mm = re.match(r"\s*[-–]\s*([^(;]+?)\s*(?:\(|;|$)", resto)
                if mm:
                    nome = mm.group(1)
                else:
                    mm = re.search(r"([^,;:.]+?),\s*(?:pedido|processo)\s*(?:n[ºo°]\.?\s*)?$", antes, re.I)
                    if mm:
                        nome = mm.group(1)
            add(proc, nome, None, "consignada")

    # 3) alto renome (art. 125)
    for ma in re.finditer(r"alto renome(.*?)(?:,\s*sendo,?\s*portanto|\.\s|$)", texto, re.I | re.S):
        if _dentro(ma.start(), legais):
            continue
        tr = ma.group(1)
        for m in RX_NUM9.finditer(tr):
            proc = m.group(1)
            depois = tr[m.end(): m.end() + 150]
            antes = tr[: m.start()]
            mm = re.match(r"\s*" + RX_NOME_PAR, depois)
            if mm and not re.search(r"\(\s*(?:Registro\s+n[ºo°]\s*)?$", antes, re.I):
                nome = mm.group(1)
            else:
                mm = re.search(r"(?:^|,|\be\b|marca de)\s*([^,()]+?)\s*\(\s*(?:Registro\s+n[ºo°]\s*)?$", antes, re.I)
                nome = mm.group(1) if mm else None
            add(proc, nome, None, "alto_renome")

    # 4) outras referências a processos (fora da transcrição legal)
    for m in RX_PROC_CIT.finditer(texto):
        if not _dentro(m.start(), legais):
            add(m.group(1), m.group(2), None, "outra")
    rx_reg = (r"(?:registro|pedido)(?:\s+de\s+registro)?(?:\s+anterior)?\s+n[ºo°]\.?\s*(\d{9})"
              r"(?:\s*" + RX_NOME_PAR + r"|,?\s*referente\s+à\s+marca\s+(?:\w+\s+)?[\"“?]\s*([^\"”?]+?)\s*[\"”?])?")
    for m in re.finditer(rx_reg, texto, re.I):
        if not _dentro(m.start(), legais):
            add(m.group(1), m.group(2) or m.group(3), None, "outra")
    for m in re.finditer(r"processo\s+n[ºo°]\.?\s*(\d{9})\s*" + RX_NOME_PAR, texto, re.I):
        if not _dentro(m.start(), legais):
            add(m.group(1), m.group(2), None, "outra")
    return cits


# ---------------------------------------------------------------------------
# Termos de uso comum: inciso VI e apostilas
# ---------------------------------------------------------------------------
RX_QUOTED = re.compile(r"\"([^\"]{1,120})\"|“([^”]{1,120})”|‘([^’]{1,120})’|«([^»]{1,120})»|"
                       r"(?<![A-Za-zÀ-ÿ])'([^']{1,120})'(?![A-Za-zÀ-ÿ])|\?([^?\"]{1,80})\?|"
                       r"[?\"“]([^?\"“”]{1,120})[?\"”]")  # último: aspas trocadas por ? de um lado só
RX_APOSTILA = re.compile(r"sem\s+(?:quaisquer\s+)?direitos?\s+(?:de\s+reivindica\w+\s+de\s+exclusividade\s+sobre\s+o\s+|ao\s+)?uso\s+exclusivo", re.I)
RX_ELEM_NOMINATIVOS = re.compile(r"(?:elementos?|termos?)\s+nominativos?", re.I)


def termos_citados(trecho: str) -> list[str]:
    out = []
    for m in RX_QUOTED.finditer(trecho):
        t = clean(next(g for g in m.groups() if g is not None))
        if t and t not in out:
            out.append(t)
    return out


def extrair_apostila(texto: str | None) -> list[dict]:
    """Devolve [{termo|None, modo}] para cada ressalva 'sem direito ao uso exclusivo ...'.
    modo: citado (entre aspas), sem_aspas (texto depois de 'da expressão'), elementos_nominativos."""
    if not texto:
        return []
    out = []
    for m in RX_APOSTILA.finditer(texto):
        resto = texto[m.end(): m.end() + 400]
        # fim da ressalva: próxima ressalva ou ponto final seguido de espaço/fim
        prox = RX_APOSTILA.search(resto)
        if prox:
            resto = resto[: prox.start()]
        qs = termos_citados(resto)
        if qs:
            for q in qs:
                out.append({"termo": q, "modo": "citado"})
            continue
        if re.match(r"\s*(?:d[oa]s?\s+)?(?:elementos?|termos?)\s+nominativos?", resto, re.I):
            out.append({"termo": None, "modo": "elementos_nominativos"})
            continue
        mm = re.match(r"\s*(?:isolad\w+\s+)?(?:d[aoe]s?\s+)?((?:palavras?|express(?:ão|ões|ao|oes)|termos?|elementos?|sinais?|vocábulos?)\s+)?"
                      r"(.+?)(?:\s*,?\s*(isoladamente|no\s+conjunto|a\s+parte\s+d[ae]).*)?\s*(?:\.(?:\s|$)|;|$)", resto, re.I | re.S)
        if mm:
            cand = clean(re.sub(r"[\"“”‘’«»?]", " ", mm.group(2)).strip(" '"))
            plural = bool(mm.group(1) and re.search(r"(?:s|ões|oes)\s*$", mm.group(1).strip(), re.I)) or bool(mm.group(3))
            if cand and len(cand) <= 120 and not re.search(r"\d{9}", cand):
                partes = re.split(r"\s*,\s*|\s+[eE]\s+", cand) if plural else [cand]
                for parte in partes:
                    parte = clean(parte)
                    if parte:
                        out.append({"termo": parte, "modo": "sem_aspas"})
                continue
        out.append({"termo": None, "modo": "nao_lido"})
    return out


RX_VI_CLAUSE = re.compile(r"(.{0,400}?)irregistr\w+\s+de\s+acordo\s+com\s+o\s+inciso\s+VI\s+do\s+art", re.I | re.S)


def extrair_termos_vi(texto: str | None) -> list[str]:
    """Termos entre aspas no trecho do indeferimento pelo inciso VI (antes da transcrição legal)."""
    if not texto:
        return []
    corpo = texto
    mlegal = ART_LEGAL.search(corpo)
    if mlegal:
        corpo = corpo[: mlegal.start()]
    m = RX_VI_CLAUSE.search(corpo)
    if not m:
        return []
    return termos_citados(m.group(1))
