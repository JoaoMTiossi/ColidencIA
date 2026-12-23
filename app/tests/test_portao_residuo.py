"""
Testes do portão de resíduo (app/pipeline/portao_residuo.py).

1. Similaridade de token: guarda de token curto e fonética com vogais.
2. Casos jurídicos de referência (Manual de Marcas do INPI e casos-modelo).
3. Conjunto separado de uso comum (app/data/gold_set_uso_comum.csv, com
   negativos — o gold_set.csv só tem positivos): mede especificidade.
4. Caminho completo de produção no gold set, com o portão aplicado também
   aos alertas da C1 (como faz o executor).
5. Auditoria: camada4 devolve os removidos com motivo; o Excel ganha a aba.
"""
from __future__ import annotations

import csv
import os

import openpyxl
import pytest

from app.config import DATA_DIR, PORTAO_RESIDUO_TAU
from app.pipeline.especificacao import camada3
from app.pipeline.fonetica import camada2
from app.pipeline.nome_identico import camada1, reclassificar_pos_c3
from app.pipeline.portao_residuo import avaliar_portao, similaridade_token, tokens_marca
from app.pipeline.relatorio import gerar_xlsx
from app.pipeline.scoring import camada4
from app.tests.test_pipeline import _marca

# ---------------------------------------------------------------------------
# 1. Similaridade de token
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("a,b", [
    ("ayro", "aria"),     # Metaphone dá "AR" = "AR"
    ("nicho", "nexia"),   # "NX" = "NX"
    ("kuyura", "core"),   # "KR" = "KR"
    ("md", "modo"),
    ("se", "sou"),
    ("bar", "mar"),       # troca de letra em palavra curta muda a palavra
])
def test_tokens_curtos_ou_so_consonantais_nao_sao_semelhantes(a, b):
    assert similaridade_token(a, b) < PORTAO_RESIDUO_TAU


@pytest.mark.parametrize("a,b", [
    ("phato", "fato"),          # Manual: identidade fonética
    ("liquovem", "lykorven"),   # Manual: colide (medicamentos)
    ("esse", "ezze"),
    ("cor", "kor"),
    ("uno", "unio"),
    ("max", "maxi"),
    ("kasaflex", "casaflex"),
    ("cavalinho", "kavallo"),
])
def test_variantes_graficas_e_foneticas_sao_semelhantes(a, b):
    assert similaridade_token(a, b) >= PORTAO_RESIDUO_TAU


def test_tokens_marca_une_sigla_e_marca_toponimo():
    assert tokens_marca("S.O.S. TELHADOS") == ["sos", "telhados"]
    assert tokens_marca("HOTEL SÃO PAULO")[-1].startswith("<topo:")
    # PORTO sozinho não é UF/capital
    assert "porto" in tokens_marca("CAFÉ DO PORTO")


# ---------------------------------------------------------------------------
# 2. Casos de referência
# ---------------------------------------------------------------------------

def _par(a, ncl_a, spec_a, b, ncl_b, spec_b):
    return {"marca_base": a, "ncl_base": ncl_a, "spec_base": spec_a,
            "marca_rpi": b, "ncl_rpi": ncl_b, "spec_rpi": spec_b}


_ACAI = "Serviços de alimentação; lanchonete; sorveteria; açaiteria"
_PIZZA = "Serviços de restaurante; pizzaria; entrega de refeições"
_BARBA = "Serviços de barbearia; cabeleireiro; corte de cabelo"
_TELE = "Serviços de telecomunicação"

REMOVE = [
    _par("AÇAÍ DO ZÉ", 43, _ACAI, "AÇAÍ DO JOÃO", 43, _ACAI),
    _par("PIZZARIA DO ZÉ", 43, _PIZZA, "PIZZARIA BELLA NAPOLI", 43, _PIZZA),
    _par("PIZZARIA DO BAIRRO", 43, _PIZZA, "PIZZARIA DO CENTRO", 43, _PIZZA),
    _par("BARBEARIA DO JOÃO", 44, _BARBA, "BARBEARIA DO PEDRO", 44, _BARBA),
    _par("CAFÉ DO PORTO", 43, "Serviços de cafeteria; restaurante",
         "CAFÉ DO BRASIL", 43, "Serviços de cafeteria; restaurante"),
    _par("BRASIL TELECOM", 38, _TELE, "OI TELECOM", 38, _TELE),                       # Manual
    _par("CLÍNICA ORTOPÉDICA DO RIO DE JANEIRO", 44, "Serviços médicos; clínica médica; ortopedia",
         "HOSPITAL DAS CLÍNICAS DO RIO DE JANEIRO", 44, "Serviços médicos; serviços hospitalares"),
    _par("ODONTO SORRISO", 44, "Serviços odontológicos; clínica odontológica",
         "ODONTO VIDA", 44, "Serviços odontológicos; clínica odontológica"),
    _par("CAFÉ COLMEIA", 30, "Café; café em grão", "CAFÉ MARIA QUITÉRIA", 30, "Café; café moído"),
    _par("INSTITUTO RELLIGARE", 41, "Educação; ensino", "INSTITUTO MACHADO MEYER", 41, "Educação; cursos"),
]

MANTEM = [
    _par("AÇAÍ DO ZÉ", 43, _ACAI, "ZÉ DO AÇAÍ", 43, _ACAI),
    _par("KING AÇAÍ", 43, _ACAI, "AÇAÍ KING", 43, _ACAI),
    _par("PIZZARIA BELLA NAPOLI", 43, _PIZZA, "BELLA NAPOLI PIZZAS", 43, _PIZZA),
    _par("BARBEARIA VIKING", 44, _BARBA, "VIKING BARBER SHOP", 44, _BARBA),
    _par("BRASIL TELECOM", 38, _TELE, "CLARO BRASIL TELECOM", 38, _TELE),             # Manual
    _par("COURO & CIA", 25, "Vestuário de couro", "COMENDADOR COURO & CIA", 25, "Vestuário de couro"),
    _par("MAX BRASIL", 12, "Turbinas de avião", "MAXXI BRAZIL", 12, "Turbinas para aeronaves"),
    _par("FACULDADE DE PINDAMONHANGABA", 41, "Ensino superior", "ESCOLA DE PINDAMONHANGABA", 41, "Ensino"),
    _par("ETIMERT", 14, "Relógios", "ETIMERT PLUS", 14, "Relógios"),
    _par("CONSTRUTORA KASAFLEX", 37, "Construção civil", "CASA FLEX FORROS & DECORAÇÕES", 37, "Instalação de forros"),
    # Laudatório na cabeça das duas marcas: continua como vigilância
    _par("TOP", 35, "Comércio de cosméticos", "TOP SENSE", 3, "Cosméticos"),
    _par("MEGA TOLDOS", 40, "Montagem de toldos", "MEGA MARMORES", 19, "Mármore; granito"),
]


@pytest.mark.parametrize("par", REMOVE, ids=lambda p: f"{p['marca_base']} x {p['marca_rpi']}")
def test_remove_quando_so_coincide_termo_fraco(par):
    mantem, motivo = avaliar_portao(par)
    assert not mantem, motivo


@pytest.mark.parametrize("par", MANTEM, ids=lambda p: f"{p['marca_base']} x {p['marca_rpi']}")
def test_mantem_reproducao_conjunto_ou_elemento_distintivo(par):
    mantem, motivo = avaliar_portao(par)
    assert mantem, motivo


# ---------------------------------------------------------------------------
# 3 e 4. Conjuntos rotulados, caminho completo de produção
# ---------------------------------------------------------------------------

def _prever_producao(row: dict) -> bool:
    """Mesmo caminho do executor: C1 → C3 → reclassificação → portão; ou
    C2 → C3 → C4 (com portão)."""
    base = [_marca(row["marca_base"], int(row["ncl_base"]), row.get("spec_base", ""))]
    rpi = [_marca(row["marca_rpi"], int(row["ncl_rpi"]), row.get("spec_rpi", ""))]
    c1, restante = camada1(base, rpi)
    if c1:
        c1 = camada3(c1)
        for a in c1:
            reclassificar_pos_c3(a)
        return any(avaliar_portao(a)[0] for a in c1)
    cands, _ = camada2(base, restante)
    return bool(camada4(camada3(cands), aplicar_portao=True))


def _matriz(path: str) -> dict[str, int]:
    m = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not (row.get("marca_base") or "").strip():
                continue
            real = (row.get("colide") or "S").strip().upper().startswith("S")
            pred = _prever_producao(row)
            m["tp" if pred and real else "fp" if pred else "fn" if real else "tn"] += 1
    return m


def test_conjunto_uso_comum_especificidade():
    """Antes do portão: 1 de 29 negativos corretos (especificidade 0,03)."""
    m = _matriz(os.path.join(DATA_DIR, "gold_set_uso_comum.csv"))
    especificidade = m["tn"] / (m["tn"] + m["fp"])
    recall = m["tp"] / (m["tp"] + m["fn"])
    print(f"\nUso comum: {m} especificidade={especificidade:.2f} recall={recall:.2f}")
    assert especificidade >= 0.55, m
    assert recall >= 0.90, m


def test_gold_set_caminho_completo_com_portao():
    """Sem o portão: 375 TP. Com o portão: 373 (perde BOUTIQUE DOS CACHORROS
    e PET CRISTAL LE BOUTIQUE × BOUTIQUE DOS PETS, que dependem de sinonímia
    CACHORROS ≈ PETS)."""
    m = _matriz(os.path.join(DATA_DIR, "gold_set.csv"))
    print(f"\nGold set com portão (C1 incluída): {m}")
    assert m["tp"] >= 372, m


# ---------------------------------------------------------------------------
# 5. Auditoria
# ---------------------------------------------------------------------------

def test_camada4_devolve_removidos_com_motivo():
    base = [_marca("AÇAÍ DO ZÉ", 43, _ACAI)]
    rpi = [_marca("AÇAÍ DO JOÃO", 43, _ACAI)]
    cands, _ = camada2(base, rpi)
    c3 = camada3(cands)
    assert camada4(c3, aplicar_portao=False), "sem o portão o par é alertado (situação anterior)"
    removidos: list[dict] = []
    assert camada4(c3, descartados=removidos, aplicar_portao=True) == []
    assert len(removidos) == 1
    assert removidos[0]["motivo_portao"]
    assert removidos[0]["marca_rpi"] == "AÇAÍ DO JOÃO"


def test_relatorio_ganha_aba_de_auditoria(tmp_path):
    removido = {**REMOVE[0], "processo_rpi": "123", "tipo_acao": "OPOSICAO",
                "score_final": 0.7, "motivo_portao": "elementos distintivos diferentes"}
    stats = {"rpi_numero": "2920", "rpi_data": "22/12/2026", "removidos_portao": 1}
    out = str(tmp_path / "r.xlsx")
    gerar_xlsx([], stats, out, descartados_portao=[removido])
    wb = openpyxl.load_workbook(out)
    assert "Removidos (termo comum)" in wb.sheetnames
    ws = wb["Removidos (termo comum)"]
    assert ws.cell(row=2, column=2).value == "AÇAÍ DO ZÉ"
    # sem removidos, o arquivo continua com as abas de sempre
    out2 = str(tmp_path / "r2.xlsx")
    gerar_xlsx([], stats, out2)
    assert "Removidos (termo comum)" not in openpyxl.load_workbook(out2).sheetnames
