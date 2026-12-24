"""
Etapa 2 — agregações sobre todas as edições já processadas (refaz tudo a cada execução; ~minutos).

Entradas (etapa 1): publicacoes/RM*.parquet, _por_edicao/despachos_citacoes/RM*.parquet,
                     _por_edicao/apostilas/RM*.parquet
Saídas: indeferimentos.parquet, pares_inpi_colidencia.parquet, termos_por_classe.parquet,
        termos_por_classe_bigramas.parquet, termos_indeferidos_vi.parquet, sobrestamentos.parquet,
        _aux/processos.parquet, para_repositorio/*, _estado/etapa2_resumo.json
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rpi_lib as L  # noqa: E402

BASE = os.getenv("RPI_BASE", "dados_rpi")
REPO = os.path.join(BASE, "para_repositorio")
TMPDB = os.getenv("RPI_TMP", os.path.join(BASE, "_tmp"))

GRUPOS_FILTRO = ("(grupo in ('indeferimento','recurso','nulidade','indeferimento_outros') or "
                 "(grupo = 'designacao_madri' and regexp_matches(lower(despacho_nome), 'indeferimento|deferimento parcial')))")


def t():
    return time.strftime("%H:%M:%S")


def copy(con, sql, path, nivel=9):
    tmp = path + ".tmp"
    con.execute(f"COPY ({sql}) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd, COMPRESSION_LEVEL {nivel}, ROW_GROUP_SIZE 200000)")
    os.replace(tmp, path)


def main() -> int:
    os.makedirs(os.path.join(BASE, "_aux"), exist_ok=True)
    os.makedirs(REPO, exist_ok=True)
    os.makedirs(TMPDB, exist_ok=True)
    dbfile = os.path.join(TMPDB, "etapa2.duckdb")
    for f in (dbfile, dbfile + ".wal"):
        if os.path.exists(f):
            os.remove(f)
    con = duckdb.connect(dbfile)  # em disco: tabelas intermediárias podem sair da memória
    con.execute(f"SET temp_directory='{TMPDB}'")
    con.execute("SET memory_limit='11GB'")
    con.execute("SET threads=4")
    con.execute("SET preserve_insertion_order=false")
    con.execute(f"create view pub as select * from read_parquet('{BASE}/publicacoes/RM*.parquet')")
    con.execute(f"create view dc as select * from read_parquet('{BASE}/_por_edicao/despachos_citacoes/RM*.parquet')")
    con.execute(f"create view ap as select * from read_parquet('{BASE}/_por_edicao/apostilas/RM*.parquet')")
    resumo: dict = {}
    con.execute(r"""
      create macro resultado(cod, nome, txt) as (
        case when cod = 'IPAS024' then 'colidente'
             when regexp_matches(lower(coalesce(nome, '')), '^notifica') then 'notificacao'
             when regexp_matches(lower(coalesce(nome, '')), 'indeferimento da peti') then 'indeterminado'
             when regexp_matches(lower(coalesce(txt, '')),
                  'mantido o indeferimento|nulo (parcialmente )?o (ato de concess[ãa]o do )?registro|registro nulo|irregistr|reproduz ou imita') then 'colidente'
             when regexp_matches(lower(coalesce(nome, '')),
                  'requerimento provido|recurso n[ãa]o provido|indeferimento|nulo|deferimento parcial') then 'colidente'
             when regexp_matches(lower(coalesce(nome, '')), 'requerimento n[ãa]o provido|recurso provido|reformad') then 'revisto'
             else 'indeterminado' end)""")

    # ------------------------------------------------------------------ lookups por processo
    print(t(), "lookups")
    con.execute("""
      create table marca_proc as
      select processo, marca, apresentacao, natureza, rpi as rpi_marca, despacho_codigo as despacho_marca from (
        select processo, marca, apresentacao, natureza, rpi, despacho_codigo,
               row_number() over (partition by processo order by (marca is not null) desc, rpi desc, despacho_seq) rn
        from pub where tem_elemento_marca and classe_seq = 0) where rn = 1""")
    con.execute("""
      create table classe_proc as
      select processo, ncl, especificacao, rpi as rpi_spec from (
        select processo, ncl, especificacao, rpi,
               row_number() over (partition by processo, ncl order by (especificacao is not null) desc, rpi desc, despacho_seq) rn
        from pub where ncl is not null) where rn = 1""")
    con.execute("""
      create table nac_proc as
      select processo, classe_nacional, especificacao as especificacao_nacional from (
        select processo, classe_nacional, especificacao,
               row_number() over (partition by processo order by rpi desc, despacho_seq) rn
        from pub where classe_nacional is not null and ncl is null) where rn = 1""")
    con.execute("""
      create table titular_proc as
      select processo, titular, titular_uf, titular_pais from (
        select processo, titular, titular_uf, titular_pais,
               row_number() over (partition by processo order by rpi desc, despacho_seq) rn
        from pub where titular is not null and classe_seq = 0) where rn = 1""")
    con.execute("""
      create table proc_vistos as
      select processo, min(rpi) primeira_rpi, max(rpi) ultima_rpi, count(distinct rpi) n_edicoes,
             string_agg(distinct despacho_codigo, ';' order by despacho_codigo) despachos
      from pub group by processo""")
    con.execute("""
      create table classes_agg as
      select processo, string_agg(cast(ncl as varchar), ';' order by ncl) ncls from classe_proc group by processo""")
    copy(con, """
      select v.processo, m.marca, m.apresentacao, m.natureza, m.rpi_marca, m.despacho_marca,
             c.ncls, n.classe_nacional, ti.titular, ti.titular_uf, ti.titular_pais,
             v.primeira_rpi, v.ultima_rpi, v.n_edicoes, v.despachos
      from proc_vistos v left join marca_proc m using (processo) left join classes_agg c using (processo)
      left join nac_proc n using (processo) left join titular_proc ti using (processo)""",
         os.path.join(BASE, "_aux", "processos.parquet"))

    # ------------------------------------------------------------------ indeferimentos
    print(t(), "indeferimentos")
    con.execute(f"""
      create table ind as
      select d.rpi, d.data_rpi, d.processo, d.despacho_seq, d.despacho_codigo, d.despacho_nome, d.grupo,
             coalesce(d.marca, m.marca) as marca,
             case when d.marca is not null then 'mesma_publicacao'
                  when m.marca is not null then 'RM' || m.rpi_marca || ' ' || m.despacho_marca end as marca_fonte,
             coalesce(d.apresentacao, m.apresentacao) as apresentacao,
             d.ncl, d.classe_seq, d.n_classes, d.especificacao, d.classe_nacional,
             d.titular, d.titular_uf, d.titular_pais,
             resultado(d.despacho_codigo, d.despacho_nome, d.texto) as resultado,
             array_to_string(d.incisos, ';') as inciso, d.incisos, d.artigos,
             list_transform(list_filter(d.citacoes, lambda c: c.tipo = 'impeditiva'),
                            lambda c: {{'processo': c.processo, 'nome': c.nome, 'ncl_citacao': c.ncl_citacao}}) as anteriores_citados,
             list_transform(list_filter(d.citacoes, lambda c: c.tipo = 'consignada'),
                            lambda c: {{'processo': c.processo, 'nome': c.nome}}) as anteriores_consignadas,
             list_filter(d.citacoes, lambda c: c.tipo in ('alto_renome', 'outra')) as outras_citacoes,
             len(list_filter(d.citacoes, lambda c: c.tipo = 'impeditiva')) as n_anteriores_citados,
             d.texto as texto_completo
      from dc d left join marca_proc m using (processo)
      where {GRUPOS_FILTRO.replace('grupo', 'd.grupo').replace('despacho_nome', 'd.despacho_nome')}""")
    copy(con, "select * from ind order by rpi desc, processo, despacho_seq, classe_seq",
         os.path.join(BASE, "indeferimentos.parquet"))
    resumo["indeferimentos"] = con.execute("""
      select count(*) linhas, count(*) filter (where classe_seq = 0) despachos,
             count(*) filter (where classe_seq = 0 and despacho_codigo = 'IPAS024') ipas024,
             count(*) filter (where classe_seq = 0 and despacho_codigo = 'IPAS024' and list_contains(incisos, 'XIX')) ipas024_xix,
             count(*) filter (where classe_seq = 0 and despacho_codigo = 'IPAS024' and list_contains(incisos, 'VI')) ipas024_vi,
             count(*) filter (where classe_seq = 0 and despacho_codigo = 'IPAS024' and marca is not null) ipas024_com_marca,
             count(*) filter (where classe_seq = 0 and despacho_codigo = 'IPAS024' and apresentacao is not null) ipas024_com_apresentacao,
             sum(n_anteriores_citados) filter (where classe_seq = 0) anteriores_citados
      from ind""").fetchdf().to_dict("records")[0]
    resumo["indeferimentos_por_codigo"] = con.execute("""
      select despacho_codigo, any_value(despacho_nome) nome, any_value(grupo) grupo, count(*) despachos,
             sum(n_anteriores_citados) citados from ind where classe_seq = 0 group by 1 order by 4 desc""").fetchdf().to_dict("records")

    # ------------------------------------------------------------------ pares
    print(t(), "pares")
    con.execute(f"""
      create table pares_base as
      select rpi, data_rpi, processo as processo_indeferido, despacho_seq, despacho_codigo, grupo,
             resultado(despacho_codigo, despacho_nome, texto) as resultado, array_to_string(incisos, ';') as incisos,
             c.processo as processo_anterior, c.nome as nome_anterior_citado, c.ncl_citacao, c.tipo as tipo_citacao
      from (select *, unnest(list_filter(citacoes, lambda x: x.tipo in ('impeditiva', 'consignada'))) as c
            from dc where classe_seq = 0 and (list_contains(incisos, 'XIX') or len(incisos) = 0) and {GRUPOS_FILTRO})""")
    # escolha da classe do lado indeferido (só chaves): a classe citada (NCL(..)N:), senão uma classe que o
    # anterior também tenha, senão a primeira
    con.execute(f"""
      create table pares_esc as
      select b.*, ic.ncl_i, ic.classe_seq
      from pares_base b
      join (select rpi, processo as processo_indeferido, despacho_seq, ncl as ncl_i, classe_seq
            from dc where {GRUPOS_FILTRO}) ic using (rpi, processo_indeferido, despacho_seq)
      left join (select processo, ncl from classe_proc) cp on cp.processo = b.processo_anterior and cp.ncl = ic.ncl_i
      qualify row_number() over (partition by b.rpi, b.processo_indeferido, b.despacho_seq, b.processo_anterior
                                 order by (ic.ncl_i = b.ncl_citacao) desc nulls last, (cp.processo is not null) desc,
                                          ic.classe_seq) = 1""")
    con.execute("create table ant as select distinct processo_anterior as processo from pares_esc")
    con.execute("""create table rel as select processo from ant union
                   select distinct processo_indeferido from pares_esc""")
    for tb in ("marca_proc", "classes_agg", "proc_vistos", "titular_proc", "nac_proc"):
        con.execute(f"create table {tb}_rel as select x.* from {tb} x semi join rel using (processo)")
    con.execute("create table cp_ant as select c.* from classe_proc c semi join ant using (processo)")
    con.execute("""
      create table primeira_a as
      select processo, min(ncl) ncl from cp_ant group by processo""")
    con.execute(f"""
      create table dc_sel as
      select rpi, processo, despacho_seq, classe_seq, marca, apresentacao, especificacao, classe_nacional,
             titular, titular_uf, titular_pais, case when classe_seq = 0 then texto end as texto
      from dc d semi join (select distinct rpi, processo_indeferido as processo, despacho_seq from pares_esc) k
           using (rpi, processo, despacho_seq)""")
    # o estimador de cardinalidade erra feio aqui (~3,5 mil vs ~700 mil linhas) e passa a construir os
    # hashes sobre o resultado largo; forçamos o plano "pares_esc sonda tabelas de consulta pequenas"
    con.execute("SET disabled_optimizers = 'join_order,build_side_probe_side'")
    con.execute(f"""
      create table pares as
      select e.rpi, e.data_rpi, e.despacho_codigo, e.grupo, e.resultado, e.incisos, e.tipo_citacao,
             e.processo_indeferido,
             coalesce(d.marca, mi.marca) as marca_indeferida, coalesce(d.apresentacao, mi.apresentacao) as apresentacao_indeferida,
             e.ncl_i as ncl_indeferido, ci.ncls as ncls_indeferido, d.especificacao as especificacao_indeferida,
             d.classe_nacional as classe_nacional_indeferido,
             d.titular as titular_indeferido, d.titular_uf as titular_uf_indeferido, d.titular_pais as titular_pais_indeferido,
             e.processo_anterior, e.nome_anterior_citado, e.ncl_citacao,
             (v.processo is not null) as anterior_encontrado,
             ma.marca as marca_anterior, ma.apresentacao as apresentacao_anterior,
             coalesce(cm.ncl, pa.ncl) as ncl_anterior, ca2.ncls as ncls_anterior,
             coalesce(cm.especificacao, cpa.especificacao, na.especificacao_nacional) as especificacao_anterior,
             na.classe_nacional as classe_nacional_anterior,
             ta.titular as titular_anterior, ta.titular_uf as titular_uf_anterior, ta.titular_pais as titular_pais_anterior,
             (cm.ncl is not null) as mesma_classe,
             v.primeira_rpi as anterior_primeira_rpi, v.ultima_rpi as anterior_ultima_rpi, v.despachos as anterior_despachos,
             d0.texto as texto_completo
      from pares_esc e
      join dc_sel d on d.rpi = e.rpi and d.processo = e.processo_indeferido and d.despacho_seq = e.despacho_seq
                and d.classe_seq = e.classe_seq
      join dc_sel d0 on d0.rpi = e.rpi and d0.processo = e.processo_indeferido and d0.despacho_seq = e.despacho_seq
                and d0.classe_seq = 0
      left join marca_proc_rel mi on mi.processo = e.processo_indeferido
      left join classes_agg_rel ci on ci.processo = e.processo_indeferido
      left join proc_vistos_rel v on v.processo = e.processo_anterior
      left join marca_proc_rel ma on ma.processo = e.processo_anterior
      left join cp_ant cm on cm.processo = e.processo_anterior and cm.ncl = e.ncl_i
      left join primeira_a pa on pa.processo = e.processo_anterior
      left join cp_ant cpa on cpa.processo = e.processo_anterior and cpa.ncl = pa.ncl
      left join classes_agg_rel ca2 on ca2.processo = e.processo_anterior
      left join nac_proc_rel na on na.processo = e.processo_anterior
      left join titular_proc_rel ta on ta.processo = e.processo_anterior""")
    con.execute("RESET disabled_optimizers")
    copy(con, "select * from pares order by rpi desc, processo_indeferido, processo_anterior",
         os.path.join(BASE, "pares_inpi_colidencia.parquet"))

    # conferência do nome: nome citado no texto x nome na base (normalizado)
    nomes = con.execute("""select nome_anterior_citado, marca_anterior from pares
                           where marca_anterior is not null and nome_anterior_citado is not null""").fetchall()
    iguais = sum(1 for a, b in nomes if L.norm_expr(a) == L.norm_expr(b))
    resumo["pares"] = con.execute("""
      select count(*) pares, count(*) filter (where tipo_citacao = 'impeditiva') impeditivas,
             count(*) filter (where tipo_citacao = 'consignada') consignadas,
             count(*) filter (where despacho_codigo = 'IPAS024' and tipo_citacao = 'impeditiva') ipas024_impeditivas,
             avg(anterior_encontrado::int) frac_anterior_encontrado,
             avg(anterior_encontrado::int) filter (where despacho_codigo = 'IPAS024' and tipo_citacao = 'impeditiva') frac_encontrado_ipas024_imped,
             avg((marca_anterior is not null)::int) frac_com_marca_anterior,
             avg((ncl_anterior is not null or classe_nacional_anterior is not null)::int) frac_com_classe_anterior,
             avg((especificacao_anterior is not null)::int) frac_com_spec_anterior,
             avg(mesma_classe::int) filter (where ncl_anterior is not null) frac_mesma_classe_quando_ha_classe,
             avg((marca_indeferida is not null)::int) frac_com_marca_indeferida
      from pares""").fetchdf().to_dict("records")[0]
    resumo["pares"]["nome_citado_igual_base"] = round(iguais / max(len(nomes), 1), 4)
    resumo["pares"]["n_comparados_nome"] = len(nomes)
    resumo["pares_por_codigo"] = con.execute("""
      select despacho_codigo, resultado, tipo_citacao, count(*) pares, round(avg(anterior_encontrado::int), 4) frac_encontrado
      from pares group by all order by pares desc""").fetchdf().to_dict("records")
    resumo["pares_encontrado_por_ano"] = con.execute("""
      select year(data_rpi) ano, count(*) pares, round(avg(anterior_encontrado::int), 4) frac_encontrado,
             round(avg((marca_indeferida is not null)::int), 4) frac_marca_indeferida
      from pares where despacho_codigo = 'IPAS024' and tipo_citacao = 'impeditiva' group by 1 order by 1""").fetchdf().to_dict("records")

    # ------------------------------------------------------------------ sobrestamentos (extra)
    print(t(), "sobrestamentos")
    copy(con, """
      select rpi, data_rpi, processo, despacho_codigo, c.processo as processo_anterior, c.nome as nome_anterior,
             'texto_complementar' as fonte
      from (select *, unnest(citacoes) c from dc where grupo = 'sobrestamento' and classe_seq = 0)
      union all
      select rpi, data_rpi, processo, despacho_codigo,
             split_part(s, ':', 1) as processo_anterior, nullif(substr(s, length(split_part(s, ':', 1)) + 2), '') as nome_anterior,
             'elemento_sobrestadores' as fonte
      from (select rpi, data_rpi, processo, despacho_codigo, unnest(string_split(sobrestadores, ' | ')) s
            from pub where sobrestadores is not null and classe_seq = 0)""",
         os.path.join(BASE, "sobrestamentos.parquet"))

    # ------------------------------------------------------------------ termos por classe (IPAS009)
    print(t(), "termos_por_classe")
    rows = con.execute("""select distinct processo, ncl, marca, titular from pub
                          where despacho_codigo = 'IPAS009' and ncl is not null""").fetchall()
    tn_cache: dict = {}
    P, N, T, U, B = [], [], [], [], []
    cls_p, cls_n, cls_t = [], [], []
    for proc, ncl, marca, tit in rows:
        tn = tn_cache.get(tit)
        if tn is None and tit is not None:
            tn = tn_cache[tit] = L.norm_titular(tit)
        cls_p.append(proc); cls_n.append(ncl); cls_t.append(tn)
        toks = L.tokens(marca)
        for u in {x for x in toks if len(x) >= 2}:
            P.append(proc); N.append(ncl); T.append(tn); U.append(u); B.append(False)
        for b in {f"{a} {c}" for a, c in zip(toks, toks[1:]) if len(a) >= 2 and len(c) >= 2}:
            P.append(proc); N.append(ncl); T.append(tn); U.append(b); B.append(True)
    con.register("ipas009_cls", pa.table({"processo": cls_p, "ncl": pa.array(cls_n, pa.int16()), "titular_norm": cls_t}))
    con.register("ipas009_tok", pa.table({"processo": P, "ncl": pa.array(N, pa.int16()), "titular_norm": T,
                                          "termo": U, "bigrama": B}))
    con.execute("""create table cls_tot as select ncl, count(distinct processo) n_pedidos_classe,
                   count(distinct titular_norm) n_titulares_classe from ipas009_cls group by ncl""")
    for bigr, nome in ((False, "termos_por_classe"), (True, "termos_por_classe_bigramas")):
        copy(con, f"""
          select k.ncl, k.termo, count(distinct k.processo) n_pedidos, count(distinct k.titular_norm) n_titulares,
                 round(count(distinct k.titular_norm) / any_value(c.n_titulares_classe), 6) frac_titulares_classe,
                 round(count(distinct k.processo) / any_value(c.n_pedidos_classe), 6) frac_pedidos_classe,
                 any_value(c.n_pedidos_classe) n_pedidos_classe, any_value(c.n_titulares_classe) n_titulares_classe
          from ipas009_tok k join cls_tot c using (ncl) where k.bigrama = {str(bigr).lower()}
          group by k.ncl, k.termo order by k.ncl, n_pedidos desc, k.termo""", os.path.join(BASE, f"{nome}.parquet"))
    resumo["termos_por_classe"] = {
        "pedidos_ipas009_distintos": con.execute("select count(distinct processo) from ipas009_cls").fetchall()[0][0],
        "linhas_unigramas": con.execute(f"select count(*) from read_parquet('{BASE}/termos_por_classe.parquet')").fetchall()[0][0],
        "linhas_bigramas": con.execute(f"select count(*) from read_parquet('{BASE}/termos_por_classe_bigramas.parquet')").fetchall()[0][0],
    }
    con.unregister("ipas009_tok")
    del P, N, T, U, B, rows

    # ------------------------------------------------------------------ termos de uso comum (VI + apostilas)
    print(t(), "termos_indeferidos_vi")
    recs = []  # termo_original, termo, classe, ncl, origem, processo, rpi, despacho_codigo, texto
    marca_lk = dict(con.execute("select processo, marca from marca_proc where marca is not null").fetchall())
    vi_rows = con.execute(r"""
      select rpi, processo, despacho_seq, despacho_codigo, ncl, classe_nacional, marca, texto_complementar
      from pub where regexp_matches(texto_complementar, 'incisos?\s+[IVXL ,e]*\bVI\b')""").fetchall()
    cache_vi: dict = {}
    n_vi_desp, n_vi_sem_termo = set(), 0
    for rpi, proc, seq, cod, ncl, nac, marca, texto in vi_rows:
        key = (rpi, proc, seq)
        if key not in cache_vi:
            incs = L.extrair_incisos(texto)
            cache_vi[key] = (("VI" in incs), L.extrair_termos_vi(texto) if "VI" in incs else [])
        is_vi, citados = cache_vi[key]
        if not is_vi:
            continue
        n_vi_desp.add(key)
        classe = str(ncl) if ncl is not None else (f"NAC {nac}" if nac else None)
        if citados:
            for q in citados:
                recs.append((q, classe, ncl, "vi_termo_citado", proc, rpi, cod, texto))
        else:
            nm = marca or marca_lk.get(proc)
            if nm:
                recs.append((nm, classe, ncl, "vi_nome_da_marca", proc, rpi, cod, texto))
            else:
                n_vi_sem_termo += 1
    ap_rows = con.execute("select rpi, processo, despacho_codigo, fonte, termo, modo, marca, ncl, classe_nacional, texto from ap").fetchall()
    n_ap_sem_termo = 0
    for rpi, proc, cod, fonte, termo, modo, marca, ncl, nac, texto in ap_rows:
        classe = str(ncl) if ncl is not None else (f"NAC {nac}" if nac else None)
        if termo:
            recs.append((termo, classe, ncl, f"apostila_{modo}", proc, rpi, cod, texto))
        elif modo == "elementos_nominativos":
            nm = marca or marca_lk.get(proc)
            if nm:
                recs.append((nm, classe, ncl, "apostila_elementos_nominativos", proc, rpi, cod, texto))
            else:
                n_ap_sem_termo += 1
        else:
            n_ap_sem_termo += 1
    tb = pa.table({
        "termo_original": [r[0] for r in recs],
        "termo": [L.norm_expr(r[0]) for r in recs],
        "classe": [r[1] for r in recs],
        "ncl": pa.array([r[2] for r in recs], pa.int16()),
        "origem": [r[3] for r in recs],
        "processo": [r[4] for r in recs],
        "rpi": pa.array([r[5] for r in recs], pa.int32()),
        "despacho_codigo": [r[6] for r in recs],
        "texto": [r[7] for r in recs],
    })
    con.register("vi_recs", tb)
    copy(con, """
      with d as (select distinct termo, termo_original, classe, ncl, origem, processo, rpi, despacho_codigo, texto
                 from vi_recs where termo is not null),
      orig0 as (select termo, classe, termo_original, count(*) n from d group by termo, classe, termo_original),
      orig as (select *, row_number() over (partition by termo, classe order by n desc, termo_original) r from orig0)
      select d.termo, d.classe, any_value(d.ncl) ncl,
             count(distinct (d.processo, d.origem)) ocorrencias,
             count(distinct d.processo) n_processos,
             string_agg(distinct d.origem, ';' order by d.origem) origens,
             any_value(o.termo_original) termo_original,
             arg_min(d.texto, d.rpi * -1) exemplo_texto,
             arg_min(d.processo, d.rpi * -1) exemplo_processo,
             max(d.rpi) ultima_rpi, min(d.rpi) primeira_rpi
      from d join orig o on o.termo = d.termo and o.classe is not distinct from d.classe and o.r = 1
      group by d.termo, d.classe order by ocorrencias desc, d.termo""", os.path.join(BASE, "termos_indeferidos_vi.parquet"))
    resumo["termos_indeferidos_vi"] = {
        "registros_brutos": len(recs), "despachos_vi": len(n_vi_desp), "vi_sem_termo_nem_marca": n_vi_sem_termo,
        "apostilas_linhas": len(ap_rows), "apostilas_sem_termo": n_ap_sem_termo,
        "por_origem": dict(Counter(r[3] for r in recs)),
        "linhas": con.execute(f"select count(*) from read_parquet('{BASE}/termos_indeferidos_vi.parquet')").fetchall()[0][0],
    }

    # ------------------------------------------------------------------ para_repositorio
    print(t(), "para_repositorio")
    copy(con, f"select * from read_parquet('{BASE}/termos_por_classe.parquet') where n_pedidos >= 2",
         os.path.join(REPO, "termos_por_classe.parquet"), nivel=19)
    copy(con, f"select * from read_parquet('{BASE}/termos_por_classe_bigramas.parquet') where n_pedidos >= 2",
         os.path.join(REPO, "termos_por_classe_bigramas.parquet"), nivel=19)
    copy(con, f"""select * exclude (exemplo_texto), left(exemplo_texto, 200) exemplo_texto
                 from read_parquet('{BASE}/termos_indeferidos_vi.parquet')""",
         os.path.join(REPO, "termos_indeferidos_vi.parquet"), nivel=19)
    copy(con, f"""select rpi, data_rpi, despacho_codigo, resultado, incisos, tipo_citacao,
                        cast(processo_indeferido as integer) processo_indeferido, marca_indeferida, apresentacao_indeferida,
                        ncl_indeferido, ncls_indeferido,
                        cast(processo_anterior as integer) processo_anterior, nome_anterior_citado, ncl_citacao,
                        anterior_encontrado, marca_anterior, apresentacao_anterior, ncl_anterior, ncls_anterior,
                        classe_nacional_anterior, mesma_classe
                 from read_parquet('{BASE}/pares_inpi_colidencia.parquet')
                 order by processo_anterior, processo_indeferido""",
         os.path.join(REPO, "pares_inpi_colidencia.parquet"), nivel=19)

    # ------------------------------------------------------------------ resumo
    resumo["publicacoes"] = con.execute("""
      select count(*) linhas, count(distinct rpi) edicoes, min(data_rpi) data_min, max(data_rpi) data_max,
             count(distinct processo) processos, count(*) filter (where classe_seq = 0) despachos,
             count(*) filter (where classe_seq = 0 and despacho_codigo = 'IPAS009') ipas009
      from pub""").fetchdf().to_dict("records")[0]
    tam = {}
    for root, _, files in os.walk(BASE):
        for f in files:
            p = os.path.join(root, f)
            tam[os.path.relpath(p, BASE)] = os.path.getsize(p)
    resumo["bytes"] = {
        "publicacoes/": sum(v for k, v in tam.items() if k.startswith("publicacoes/")),
        "_por_edicao/": sum(v for k, v in tam.items() if k.startswith("_por_edicao/")),
        **{k: v for k, v in tam.items() if "/" not in k and k.endswith(".parquet")},
        "_aux/processos.parquet": tam.get("_aux/processos.parquet"),
        "para_repositorio/": {k: v for k, v in tam.items() if k.startswith("para_repositorio/")},
        "para_repositorio_total": sum(v for k, v in tam.items() if k.startswith("para_repositorio/")),
    }
    with open(os.path.join(BASE, "_estado", "etapa2_resumo.json"), "w") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps(resumo, ensure_ascii=False, indent=1, default=str))
    con.close()
    for f in (dbfile, dbfile + ".wal"):
        if os.path.exists(f):
            os.remove(f)
    print(t(), "fim")
    return 0


if __name__ == "__main__":
    sys.exit(main())
