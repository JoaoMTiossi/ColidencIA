"""
Etapa 1 — por edição: baixa RM{n}.zip, abre num diretório temporário novo, faz o parse em
streaming de TODOS os despachos, grava Parquet por edição, apaga zip/XML e marca o checkpoint.

Uso:
  python3 -I rpi_etapa1.py --de 2920 --ate 2869 [--local-zips DIR] [--max-edicoes N]

Retomável: edições com status "ok" no checkpoint (e arquivos presentes) são puladas.
Para com código != 0 quando: servidor recusa/bloqueia (403/429), falhas seguidas,
ou o formato muda de um jeito que não sabemos ler com segurança.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rpi_lib as L  # noqa: E402

BASE = os.getenv("RPI_BASE", "dados_rpi")
WORK = os.getenv("RPI_WORK", os.path.join(BASE, "_work"))
URL = "https://revistas.inpi.gov.br/txt/RM{n}.zip"
CKPT = os.path.join(BASE, "_estado", "checkpoint.json")
LOG = os.path.join(BASE, "_estado", "etapa1.log")

# Referência para datas esperadas: RM2920 = 22/12/2026, semanal às terças
REF_N, REF_DATA = 2920, datetime(2026, 12, 22).date()

MAX_ZIP = 200 * 1024 * 1024       # 200 MB zipado
MAX_XML = 1024 * 1024 * 1024      # 1 GB aberto
MAX_RATIO = 100                   # proteção contra zip-bomba

# Impressão digital de referência (RM2919/RM2920)
TAGS_REF = {"revista", "processo", "apostila", "classe-nacional", "especificacao", "sub-classes-nacional",
            "sub-classe-nacional", "classes-vienna", "classe-vienna", "dados-de-madri", "despachos", "despacho",
            "protocolo", "cedentes", "cedente", "cessionarios", "cessionario", "procurador", "requerente",
            "texto-complementar", "texto-sobrestamento", "lista-classe-nice", "classe-nice", "status",
            "traducao-especificacao", "marca", "nome", "prioridade-unionista", "prioridade", "sobrestadores",
            "sobrestador", "titulares", "titular"}

PUB_SCHEMA = pa.schema([
    ("rpi", pa.int32()), ("data_rpi", pa.date32()), ("processo", pa.string()),
    ("despacho_seq", pa.int8()), ("n_despachos", pa.int8()),
    ("despacho_codigo", pa.string()), ("despacho_nome", pa.string()),
    ("marca", pa.string()), ("apresentacao", pa.string()), ("natureza", pa.string()),
    ("tem_elemento_marca", pa.bool_()),
    ("ncl", pa.int16()), ("ncl_codigo_original", pa.string()), ("ncl_status", pa.string()),
    ("classe_seq", pa.int16()), ("n_classes", pa.int16()),
    ("especificacao", pa.string()), ("traducao_especificacao", pa.string()), ("classe_nacional", pa.string()),
    ("titular", pa.string()), ("titular_uf", pa.string()), ("titular_pais", pa.string()),
    ("titulares_outros", pa.string()), ("procurador", pa.string()),
    ("texto_complementar", pa.string()), ("texto_sobrestamento", pa.string()), ("apostila", pa.string()),
    ("sobrestadores", pa.string()), ("classes_vienna", pa.string()), ("madri_inscricao", pa.string()),
    ("data_deposito", pa.date32()), ("data_concessao", pa.date32()), ("data_vigencia", pa.date32()),
    ("protocolo_numero", pa.string()), ("protocolo_data", pa.date32()), ("protocolo_servico", pa.string()),
    ("protocolo_requerente", pa.string()), ("protocolo_requerente_pais", pa.string()),
    ("protocolo_requerente_uf", pa.string()), ("protocolo_procurador", pa.string()),
])

CIT_STRUCT = pa.struct([("processo", pa.string()), ("nome", pa.string()),
                        ("ncl_citacao", pa.int16()), ("tipo", pa.string())])
DESP_SCHEMA = pa.schema([
    ("rpi", pa.int32()), ("data_rpi", pa.date32()), ("processo", pa.string()),
    ("despacho_seq", pa.int8()), ("despacho_codigo", pa.string()), ("despacho_nome", pa.string()),
    ("grupo", pa.string()), ("marca", pa.string()), ("apresentacao", pa.string()),
    ("ncl", pa.int16()), ("classe_seq", pa.int16()), ("n_classes", pa.int16()), ("especificacao", pa.string()),
    ("classe_nacional", pa.string()),
    ("titular", pa.string()), ("titular_uf", pa.string()), ("titular_pais", pa.string()),
    ("incisos", pa.list_(pa.string())), ("artigos", pa.list_(pa.string())),
    ("citacoes", pa.list_(CIT_STRUCT)), ("n_citacoes", pa.int16()),
    ("termos_vi_citados", pa.list_(pa.string())),
    ("texto", pa.string()),
])
AP_SCHEMA = pa.schema([
    ("rpi", pa.int32()), ("data_rpi", pa.date32()), ("processo", pa.string()),
    ("despacho_codigo", pa.string()), ("fonte", pa.string()), ("termo", pa.string()), ("modo", pa.string()),
    ("marca", pa.string()), ("ncl", pa.int16()), ("classe_nacional", pa.string()), ("texto", pa.string()),
])


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}Z {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def load_ckpt() -> dict:
    if os.path.exists(CKPT):
        with open(CKPT) as f:
            return json.load(f)
    return {"edicoes": {}}


def save_ckpt(ck: dict) -> None:
    tmp = CKPT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(ck, f, ensure_ascii=False, indent=1, default=str, sort_keys=True)
    os.replace(tmp, CKPT)


def grupo_despacho(codigo: str | None, nome: str | None) -> str:
    n = (nome or "").lower()
    if codigo == "IPAS024":
        return "indeferimento"
    if "sobrestamento" in n:
        return "sobrestamento"
    if "recurso" in n:
        return "recurso"
    if "nulidade" in n or re.search(r"requerimento\s+(?:n[ãa]o\s+)?provido|nulo o registro|nulidade", n):
        return "nulidade"
    if "designa" in n:
        return "designacao_madri"
    if "indeferimento" in n:
        return "indeferimento_outros"
    return "outros"


class Bloqueio(Exception):
    pass


SEQ_503 = [0]  # 503 consecutivos (qualquer edição); 3 seguidos = servidor indisponível -> parar


def baixar(n: int, destino: str, local_zips: str | None) -> dict:
    """Baixa RM{n}.zip em `destino`. Retorna {'ok':bool,'http':int|None,'motivo':str,'origem':str}."""
    if local_zips:
        src = os.path.join(local_zips, f"RM{n}.zip")
        if os.path.isfile(src):
            shutil.copyfile(src, destino)
            return {"ok": True, "http": None, "motivo": "", "origem": "local"}
    esperas = [5, 15, 45]
    ultimo = {}
    for tentativa in range(4):
        retomar = ["-C", "-"] if (tentativa > 0 and os.path.exists(destino) and os.path.getsize(destino) > 0) else []
        cmd = ["curl", "-sS", "--fail", "-L", "--max-redirs", "3", "--proto", "=https", *retomar,
               "--connect-timeout", "30", "--max-time", "600", "--max-filesize", str(MAX_ZIP),
               "-A", "Mozilla/5.0 (compatible; rpi-marcas-downloader/1.0)",
               "-o", destino, "-w", "%{http_code}", URL.format(n=n)]
        p = subprocess.run(cmd, capture_output=True, text=True)
        code = int(p.stdout.strip()[-3:]) if p.stdout.strip()[-3:].isdigit() else None
        ultimo = {"ok": False, "http": code, "motivo": (p.stderr or "").strip()[:300], "origem": "rede"}
        if p.returncode == 0 and code in (200, 206) and os.path.getsize(destino) > 0:
            SEQ_503[0] = 0
            return {"ok": True, "http": code, "motivo": "", "origem": "rede", "tentativas": tentativa + 1}
        if code in (401, 403, 429):
            raise Bloqueio(f"RM{n}: HTTP {code} — servidor recusou/bloqueou. {ultimo['motivo']}")
        SEQ_503[0] = SEQ_503[0] + 1 if code == 503 else 0
        if SEQ_503[0] >= 3:
            raise Bloqueio(f"RM{n}: HTTP 503 em 3 tentativas seguidas — servidor indisponível/recusando. {ultimo['motivo']}")
        if code == 404:
            return ultimo | {"motivo": "HTTP 404 (edição inexistente no servidor)"}
        if tentativa < 3:
            log(f"RM{n}: tentativa {tentativa + 1} falhou (http={code}, rc={p.returncode}): {ultimo['motivo'][:120]}; "
                f"aguardando {esperas[tentativa]}s")
            time.sleep(esperas[tentativa])
    return ultimo


def abrir_zip(zpath: str, outdir: str) -> str:
    """Valida e extrai o único XML do zip para outdir/rpi.xml (nome fixo, sem confiar no nome interno)."""
    with zipfile.ZipFile(zpath) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        xmls = [i for i in infos if i.filename.lower().endswith(".xml")]
        if len(xmls) != 1:
            raise ValueError(f"zip com {len(xmls)} XMLs: {[i.filename for i in infos][:10]}")
        i = xmls[0]
        if "/" in i.filename or "\\" in i.filename or ".." in i.filename:
            raise ValueError(f"nome suspeito no zip: {i.filename!r}")
        if i.file_size > MAX_XML or (i.compress_size and i.file_size / max(i.compress_size, 1) > MAX_RATIO):
            raise ValueError(f"tamanho suspeito: {i.file_size} / {i.compress_size}")
        out = os.path.join(outdir, "rpi.xml")
        total = 0
        with zf.open(i) as src, open(out, "wb") as dst:
            while True:
                buf = src.read(1 << 20)
                if not buf:
                    break
                total += len(buf)
                if total > MAX_XML:
                    raise ValueError("XML excede limite ao extrair")
                dst.write(buf)
        return out, i.filename, i.file_size


def write_parquet(rows_or_table, schema, path: str) -> int:
    tbl = rows_or_table if isinstance(rows_or_table, pa.Table) else pa.Table.from_pylist(rows_or_table, schema=schema)
    tmp = path + ".tmp"
    pq.write_table(tbl, tmp, compression="zstd", compression_level=6, use_dictionary=True)
    os.replace(tmp, path)
    return tbl.num_rows


def processar_xml(xml_path: str, n: int) -> dict:
    stats: dict = {}
    pub_rows = list(L.iter_publicacoes(xml_path, stats))
    desp_rows, ap_rows = derivar(pub_rows)
    return {"stats": stats, "pub": pub_rows, "desp": desp_rows, "ap": ap_rows}


def derivar(pub_rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """A partir das linhas de publicacoes (na ordem do XML), extrai despachos com fundamento/citação
    e ressalvas de apostila. Usado na etapa 1 e na re-extração local (rpi_reextrair.py)."""
    desp_rows, ap_rows = [], []
    last_key, cache = None, None
    for row in pub_rows:
        cod, nome, texto = row["despacho_codigo"], row["despacho_nome"], row["texto_complementar"]
        key = (row["processo"], row["despacho_seq"])
        if key != last_key:  # linhas de um mesmo despacho chegam em sequência (uma por classe)
            last_key = key
            if texto:
                incs = L.extrair_incisos(texto)
                cache = (L.extrair_citacoes(texto, row["processo"]), incs, L.extrair_artigos(texto),
                         L.extrair_termos_vi(texto) if "VI" in incs else [])
            else:
                cache = ([], [], [], [])
        cits, incs, arts, tvi = cache
        if cod == "IPAS024" or cits:
            desp_rows.append({
                "rpi": row["rpi"], "data_rpi": row["data_rpi"], "processo": row["processo"],
                "despacho_seq": row["despacho_seq"], "despacho_codigo": cod, "despacho_nome": nome,
                "grupo": grupo_despacho(cod, nome), "marca": row["marca"], "apresentacao": row["apresentacao"],
                "ncl": row["ncl"], "classe_seq": row["classe_seq"], "n_classes": row["n_classes"],
                "especificacao": row["especificacao"], "classe_nacional": row["classe_nacional"],
                "titular": row["titular"], "titular_uf": row["titular_uf"], "titular_pais": row["titular_pais"],
                "incisos": incs, "artigos": arts, "citacoes": cits, "n_citacoes": len(cits),
                "termos_vi_citados": tvi, "texto": texto,
            })
        # apostilas: elemento <apostila> (uma vez por processo) e ressalvas no texto-complementar
        # (uma vez por despacho); a classe vai em cada linha de classe.
        fontes = []
        if row["despacho_seq"] == 0 and row["apostila"]:
            fontes.append(("apostila", row["apostila"]))
        if texto:
            fontes.append(("texto_complementar", texto))
        for fonte, txt in fontes:
            if not L.RX_APOSTILA.search(txt):
                continue
            for t in L.extrair_apostila(txt):
                ap_rows.append({"rpi": row["rpi"], "data_rpi": row["data_rpi"], "processo": row["processo"],
                                "despacho_codigo": cod, "fonte": fonte, "termo": t["termo"], "modo": t["modo"],
                                "marca": row["marca"], "ncl": row["ncl"], "classe_nacional": row["classe_nacional"],
                                "texto": txt})
    return desp_rows, ap_rows


def validar(n: int, res: dict) -> tuple[list[str], list[str], dict]:
    """Retorna (erros_fatais, avisos, metricas)."""
    st = res["stats"]
    erros, avisos = [], []
    if st.get("rpi") != n:
        erros.append(f"número da revista no XML = {st.get('rpi')} (esperado {n})")
    if st.get("data_rpi") is None:
        erros.append("data da revista ilegível")
    else:
        esperado = REF_DATA - timedelta(days=7 * (REF_N - n))
        dif = (st["data_rpi"] - esperado).days
        if abs(dif) > 3:
            avisos.append(f"data {st['data_rpi']} difere {dif} dias da sequência semanal esperada ({esperado})")
    tags = set(st.get("tag_count", {}))
    faltam = L.TAGS_CRITICAS - tags
    if faltam:
        erros.append(f"tags críticas ausentes: {sorted(faltam)}")
    attrs = {tuple(a.split("@")) for a in st.get("attr_seen", [])}
    faltam_a = {f"{t}@{a}" for t, a in L.ATTRS_CRITICOS} - {f"{t}@{a}" for t, a in attrs}
    if faltam_a:
        erros.append(f"atributos críticos ausentes: {sorted(faltam_a)}")
    novas = tags - TAGS_REF
    if novas:
        avisos.append(f"tags novas (não vistas em 2919/2920): {sorted(novas)}")
    if st.get("n_processos", 0) < 1000:
        erros.append(f"poucos processos: {st.get('n_processos')}")
    desp = st.get("despachos", {})
    # métricas de texto (por despacho, sem duplicar por classe)
    d0 = [r for r in res["desp"] if r["classe_seq"] == 0]
    ind = [r for r in d0 if r["despacho_codigo"] == "IPAS024"]
    xix = [r for r in ind if "XIX" in r["incisos"]]
    vi = [r for r in ind if "VI" in r["incisos"]]
    sem_fund = [r for r in ind if not r["incisos"] and not r["artigos"]]
    xix_sem_cit = [r for r in xix if not any(c["tipo"] in ("impeditiva", "consignada") for c in r["citacoes"])]
    tipos = Counter(c["tipo"] for r in ind for c in r["citacoes"])
    pub = res["pub"]
    n009 = desp.get("IPAS009", 0)
    m = {
        "n_processos": st.get("n_processos"), "n_linhas_publicacoes": len(pub),
        "IPAS009": n009, "IPAS024": desp.get("IPAS024", 0), "IPAS423": desp.get("IPAS423", 0),
        "ind_cita_art124": sum(1 for r in ind if "124" in r["artigos"]),
        "ind_xix": len(xix), "ind_vi": len(vi), "ind_sem_fundamento_lido": len(sem_fund),
        "ind_xix_sem_citacao": len(xix_sem_cit), "cit_impeditivas": tipos.get("impeditiva", 0),
        "cit_consignadas": tipos.get("consignada", 0), "cit_alto_renome": tipos.get("alto_renome", 0),
        "cit_outras": tipos.get("outra", 0),
        "outros_despachos_com_citacao": dict(Counter(r["despacho_codigo"] for r in d0 if r["despacho_codigo"] != "IPAS024")),
        "apostilas": len(res["ap"]), "apostilas_nao_lidas": sum(1 for a in res["ap"] if a["modo"] == "nao_lido"),
        "ipas009_sem_nome": sum(1 for r in pub if r["despacho_codigo"] == "IPAS009" and r["classe_seq"] == 0 and not r["marca"]),
    }
    if desp.get("IPAS024", 0) != len(ind):
        erros.append(f"IPAS024 contados {desp.get('IPAS024')} != extraídos {len(ind)}")
    if ind:
        if len(sem_fund) / len(ind) > 0.10:
            erros.append(f"{len(sem_fund)}/{len(ind)} indeferimentos sem inciso/artigo reconhecido — texto mudou?")
        if xix and len(xix_sem_cit) / len(xix) > 0.10:
            erros.append(f"{len(xix_sem_cit)}/{len(xix)} indeferimentos XIX sem citação reconhecida — formato da citação mudou?")
        elif xix_sem_cit:
            avisos.append(f"{len(xix_sem_cit)} indeferimentos XIX sem citação (ex.: {xix_sem_cit[0]['processo']})")
    else:
        avisos.append("edição sem IPAS024")
    if n009 == 0:
        avisos.append("edição sem IPAS009")
    return erros, avisos, m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--de", type=int, required=True, help="edição mais nova")
    ap.add_argument("--ate", type=int, required=True, help="edição mais antiga")
    ap.add_argument("--local-zips", default=None)
    ap.add_argument("--max-edicoes", type=int, default=10 ** 6)
    ap.add_argument("--reprocessar", action="store_true")
    a = ap.parse_args()

    for d in ("publicacoes", "_por_edicao/despachos_citacoes", "_por_edicao/apostilas", "_estado"):
        os.makedirs(os.path.join(BASE, d), exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    ck = load_ckpt()
    feitas = 0
    falhas_seguidas = 0
    ultimo_download = 0.0
    for n in range(a.de, a.ate - 1, -1):
        if feitas >= a.max_edicoes:
            break
        e = ck["edicoes"].get(str(n), {})
        arqs = [os.path.join(BASE, "publicacoes", f"RM{n}.parquet"),
                os.path.join(BASE, "_por_edicao/despachos_citacoes", f"RM{n}.parquet"),
                os.path.join(BASE, "_por_edicao/apostilas", f"RM{n}.parquet")]
        if e.get("status") == "ok" and all(os.path.exists(p) for p in arqs) and not a.reprocessar:
            continue
        if e.get("status") == "ausente" and not a.reprocessar:
            continue
        tmpdir = tempfile.mkdtemp(prefix=f"RM{n}_", dir=WORK)
        t0 = time.time()
        try:
            espera = 2.0 - (time.time() - ultimo_download)
            if espera > 0:
                time.sleep(espera)
            zdir = os.path.join(tmpdir, "zip")
            xdir = os.path.join(tmpdir, "xml")
            os.mkdir(zdir)
            os.mkdir(xdir)
            zpath = os.path.join(zdir, f"RM{n}.zip")
            dl = baixar(n, zpath, a.local_zips)
            ultimo_download = time.time()
            if not dl["ok"]:
                status = "ausente" if dl.get("http") == 404 else "falhou"
                ck["edicoes"][str(n)] = {"status": status, "motivo": dl.get("motivo"), "http": dl.get("http"),
                                         "quando": datetime.now(timezone.utc).isoformat()}
                save_ckpt(ck)
                log(f"RM{n}: {status} — {dl.get('motivo')}")
                falhas_seguidas += 1
                if falhas_seguidas >= 3:
                    log("3 falhas seguidas — parando.")
                    return 3
                log("pausa de 60 s após falha, antes da próxima edição")
                time.sleep(60)
                continue
            zsize = os.path.getsize(zpath)
            xml, nome_interno, xsize = abrir_zip(zpath, xdir)
            os.remove(zpath)
            res = processar_xml(xml, n)
            os.remove(xml)
            erros, avisos, met = validar(n, res)
            if erros:
                ck["edicoes"][str(n)] = {"status": "formato", "erros": erros, "avisos": avisos, "metricas": met,
                                         "quando": datetime.now(timezone.utc).isoformat()}
                save_ckpt(ck)
                log(f"RM{n}: PARADA por formato: {erros}")
                return 4
            npub = write_parquet(res["pub"], PUB_SCHEMA, arqs[0])
            ndesp = write_parquet(res["desp"], DESP_SCHEMA, arqs[1])
            nap = write_parquet(res["ap"], AP_SCHEMA, arqs[2])
            st = res["stats"]
            ck["edicoes"][str(n)] = {
                "status": "ok", "data_rpi": str(st["data_rpi"]), "zip_bytes": zsize, "xml_bytes": xsize,
                "xml_nome_interno": nome_interno, "origem": dl["origem"], "linhas": {"publicacoes": npub,
                "despachos_citacoes": ndesp, "apostilas": nap}, "metricas": met, "avisos": avisos,
                "despachos": st["despachos"], "despacho_nomes": st["despacho_nomes"],
                "tags": st["tag_count"], "attrs": st["attr_seen"],
                "segundos": round(time.time() - t0, 1), "quando": datetime.now(timezone.utc).isoformat(),
            }
            save_ckpt(ck)
            falhas_seguidas = 0
            feitas += 1
            log(f"RM{n} ({st['data_rpi']}): ok {round(time.time() - t0, 1)}s zip={zsize // 1024}KB "
                f"proc={met['n_processos']} linhas={npub} IPAS009={met['IPAS009']} IPAS024={met['IPAS024']} "
                f"XIX={met['ind_xix']} VI={met['ind_vi']} imped={met['cit_impeditivas']} apost={nap}"
                + (f" AVISOS={avisos}" if avisos else ""))
        except Bloqueio as ex:
            ck["edicoes"][str(n)] = {"status": "bloqueio", "motivo": str(ex), "quando": datetime.now(timezone.utc).isoformat()}
            save_ckpt(ck)
            log(f"PARADA: {ex}")
            return 2
        except Exception as ex:  # noqa: BLE001
            ck["edicoes"][str(n)] = {"status": "falhou", "motivo": f"{type(ex).__name__}: {ex}"[:500],
                                     "quando": datetime.now(timezone.utc).isoformat()}
            save_ckpt(ck)
            log(f"RM{n}: ERRO {type(ex).__name__}: {ex}\n{traceback.format_exc()[-1500:]}")
            falhas_seguidas += 1
            if falhas_seguidas >= 3:
                log("3 falhas seguidas — parando.")
                return 3
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
    log(f"fim do intervalo {a.de}..{a.ate}: {feitas} edições processadas nesta execução")
    return 0


if __name__ == "__main__":
    sys.exit(main())
