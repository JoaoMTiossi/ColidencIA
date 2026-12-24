"""
Re-extração local: regenera _por_edicao/despachos_citacoes e _por_edicao/apostilas a partir de
publicacoes/RM{n}.parquet com a versão atual de rpi_lib (sem baixar nada). Atualiza as métricas
no checkpoint. Uso: python3 -I rpi_reextrair.py [n1 n2 ...]   (sem argumentos = todas as edições ok)
"""
import json
import os
import sys

import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rpi_etapa1 as E  # noqa: E402

ck = E.load_ckpt()
alvo = [int(x) for x in sys.argv[1:]] or sorted((int(k) for k, v in ck["edicoes"].items() if v.get("status") == "ok"), reverse=True)
for n in alvo:
    p = os.path.join(E.BASE, "publicacoes", f"RM{n}.parquet")
    pub = pq.read_table(p).to_pylist()  # ordem original do XML (linhas gravadas em sequência)
    desp, ap = E.derivar(pub)
    st = {"rpi": n, "data_rpi": pub[0]["data_rpi"], "n_processos": len({r["processo"] for r in pub}),
          "despachos": ck["edicoes"][str(n)]["despachos"], "tag_count": ck["edicoes"][str(n)]["tags"],
          "attr_seen": ck["edicoes"][str(n)]["attrs"]}
    erros, avisos, met = E.validar(n, {"stats": st, "pub": pub, "desp": desp, "ap": ap})
    if erros:
        print(f"RM{n}: ERROS {erros}")
        continue
    E.write_parquet(desp, E.DESP_SCHEMA, os.path.join(E.BASE, "_por_edicao/despachos_citacoes", f"RM{n}.parquet"))
    E.write_parquet(ap, E.AP_SCHEMA, os.path.join(E.BASE, "_por_edicao/apostilas", f"RM{n}.parquet"))
    ck = E.load_ckpt()
    e = ck["edicoes"][str(n)]
    e["metricas"], e["avisos"] = met, avisos
    e["linhas"]["despachos_citacoes"], e["linhas"]["apostilas"] = len(desp), len(ap)
    e["reextraido"] = True
    E.save_ckpt(ck)
    print(f"RM{n}: desp={len(desp)} ap={len(ap)} imped={met['cit_impeditivas']} outras={met['cit_outras']}")
