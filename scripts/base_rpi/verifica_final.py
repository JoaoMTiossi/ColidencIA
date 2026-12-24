"""Verificação final: contagens de referência, amostras de cada tabela, tamanhos, edições e falhas."""
import json
import os
import re
import sys

import duckdb
import pandas as pd

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 60)
pd.set_option("display.max_colwidth", 38)

B = os.getenv("RPI_BASE", "dados_rpi")
con = duckdb.connect()
con.execute(f"create view pub as select * from read_parquet('{B}/publicacoes/RM*.parquet')")
con.execute(f"create view dc as select * from read_parquet('{B}/_por_edicao/despachos_citacoes/RM*.parquet')")


def q(sql):
    return con.execute(sql).fetchdf()


print("=" * 100)
print("1) RM2920 — referência: 9.553 IPAS009, 2.386 IPAS024 (2.329 citam o art. 124), 664 IPAS423")
print(q("""select count(*) filter (where despacho_codigo='IPAS009') ipas009,
                  count(*) filter (where despacho_codigo='IPAS024') ipas024,
                  count(*) filter (where despacho_codigo='IPAS423') ipas423
           from pub where rpi=2920 and classe_seq=0""").to_string(index=False))
print(q("""select count(*) ipas024, count(*) filter (where list_contains(artigos,'124')) cita_art124
           from dc where rpi=2920 and despacho_codigo='IPAS024' and classe_seq=0""").to_string(index=False))

print("\n2) RM2919+RM2920 — referência: 4.892 indeferimentos, 4.223 XIX, 471 VI, 6.881 anteriores citados")
print(q("""select count(*) indeferimentos,
                  count(*) filter (where list_contains(incisos,'XIX')) xix,
                  count(*) filter (where list_contains(incisos,'VI')) vi,
                  sum(len(list_filter(citacoes, lambda c: c.tipo='impeditiva'))) anteriores_citados_impeditivos,
                  sum(len(list_filter(citacoes, lambda c: c.tipo='consignada'))) consignadas
           from dc where rpi in (2919,2920) and despacho_codigo='IPAS024' and classe_seq=0""").to_string(index=False))
# reprodução da medição de referência: só o ÚLTIMO despacho de cada processo
print("   reprodução 'só o último despacho de cada processo' (explica a diferença):")
print(q(r"""with ult as (select * from pub where rpi in (2919,2920) and classe_seq=0 and despacho_seq = n_despachos-1)
           select count(*) filter (where despacho_codigo='IPAS024') indeferimentos,
                  count(*) filter (where despacho_codigo='IPAS024' and texto_complementar like '%inciso XIX%') xix,
                  sum(len(regexp_extract_all(texto_complementar, 'Processo \d{9} \('))) filter (where despacho_codigo='IPAS024') citacoes_processo_n
           from ult""").to_string(index=False))
print(q(r"""select processo, rpi, n_despachos, despacho_seq from pub
           where rpi in (2919,2920) and classe_seq=0 and despacho_codigo='IPAS024' and n_despachos>1
             and despacho_seq < n_despachos-1 and texto_complementar like '%inciso XIX%'""").to_string(index=False))

print("\n" + "=" * 100)
tabelas = {
    "publicacoes": f"read_parquet('{B}/publicacoes/RM*.parquet')",
    "indeferimentos": f"read_parquet('{B}/indeferimentos.parquet')",
    "pares_inpi_colidencia": f"read_parquet('{B}/pares_inpi_colidencia.parquet')",
    "termos_por_classe": f"read_parquet('{B}/termos_por_classe.parquet')",
    "termos_por_classe_bigramas": f"read_parquet('{B}/termos_por_classe_bigramas.parquet')",
    "termos_indeferidos_vi": f"read_parquet('{B}/termos_indeferidos_vi.parquet')",
    "sobrestamentos (extra)": f"read_parquet('{B}/sobrestamentos.parquet')",
}
amostra_cols = {
    "publicacoes": "rpi, data_rpi, processo, despacho_codigo, left(despacho_nome,30) despacho_nome, marca, apresentacao, natureza, ncl, left(especificacao,30) especificacao, left(titular,28) titular, titular_uf, titular_pais, left(procurador,20) procurador, left(texto_complementar,30) texto_complementar",
    "indeferimentos": "rpi, data_rpi, processo, despacho_codigo, marca, ncl, left(especificacao,25) especificacao, left(titular,25) titular, inciso, anteriores_citados, left(texto_completo,40) texto_completo",
    "pares_inpi_colidencia": "rpi, despacho_codigo, tipo_citacao, processo_indeferido, marca_indeferida, ncl_indeferido, left(especificacao_indeferida,20) espec_ind, processo_anterior, nome_anterior_citado, anterior_encontrado, marca_anterior, ncl_anterior, left(especificacao_anterior,20) espec_ant",
    "termos_por_classe": "*",
    "termos_por_classe_bigramas": "*",
    "termos_indeferidos_vi": "termo, classe, ocorrencias, n_processos, origens, termo_original, left(exemplo_texto,60) exemplo_texto, exemplo_processo",
    "sobrestamentos (extra)": "*",
}
filtros = {
    "publicacoes": "where rpi = 2920 and marca is not null",
    "indeferimentos": "where marca is not null and n_anteriores_citados > 0",
    "pares_inpi_colidencia": "where anterior_encontrado and marca_indeferida is not null",
    "termos_por_classe": "where n_pedidos >= 20",
    "termos_por_classe_bigramas": "where n_pedidos >= 10",
    "termos_indeferidos_vi": "",
    "sobrestamentos (extra)": "",
}
for nome, src in tabelas.items():
    n = con.execute(f"select count(*) from {src}").fetchall()[0][0]
    print(f"\n--- {nome}: {n:,} linhas — 5 linhas de amostra")
    print(q(f"select {amostra_cols[nome]} from {src} {filtros[nome]} order by hash(concat_ws('|', *columns(*))) limit 5").to_string(index=False))

print("\n" + "=" * 100)
print("Tamanho em disco")


def du(p):
    if os.path.isfile(p):
        return os.path.getsize(p)
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(p) for f in fs)


for p in ["publicacoes", "indeferimentos.parquet", "pares_inpi_colidencia.parquet", "termos_por_classe.parquet",
          "termos_por_classe_bigramas.parquet", "termos_indeferidos_vi.parquet", "sobrestamentos.parquet",
          "_aux", "_por_edicao", "para_repositorio", "."]:
    print(f"  {p:40s} {du(os.path.join(B, p)) / 1e6:10.1f} MB")
for f in sorted(os.listdir(os.path.join(B, "para_repositorio"))):
    print(f"     para_repositorio/{f:40s} {du(os.path.join(B, 'para_repositorio', f)) / 1e6:8.2f} MB")

ck = json.load(open(os.path.join(B, "_estado", "checkpoint.json")))
ok = sorted(int(k) for k, v in ck["edicoes"].items() if v["status"] == "ok")
outros = {k: (v["status"], v.get("motivo") or v.get("erros")) for k, v in ck["edicoes"].items() if v["status"] != "ok"}
datas = sorted(v["data_rpi"] for v in ck["edicoes"].values() if v["status"] == "ok")
faltando = sorted(set(range(min(ok), max(ok) + 1)) - set(ok)) if ok else []
print(f"\nEdições ok: {len(ok)} (RM{min(ok)}..RM{max(ok)}), datas {datas[0]} a {datas[-1]}")
print(f"Lacunas na sequência: {faltando}")
print(f"Edições com problema: {outros or 'nenhuma'}")
av = {k: v["avisos"] for k, v in ck["edicoes"].items() if v.get("avisos")}
print(f"Edições com avisos: {len(av)}")
for k in sorted(av, reverse=True)[:400]:
    print(f"   RM{k}: {av[k]}")
