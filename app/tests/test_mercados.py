"""Afinidade por especificação via mercados (app/pipeline/mercados.py)."""
from __future__ import annotations

import pytest

import app.pipeline.especificacao as E
import app.pipeline.nome_identico as NI
import app.pipeline.scoring as S
from app.pipeline.mercados import (
    afinidade_entre_mercados,
    afinidade_especificacao,
    mercados_nome,
    perfil_especificacao,
)

MASSAS = "Massas alimentícias; Macarrão; Talharim;"
CARGAS = "Transporte rodoviário de cargas; Armazenagem de mercadorias; Frete;"


class TestPerfil:
    def test_item_de_venda_da_35_herda_mercado_do_objeto(self):
        p = perfil_especificacao("Comércio de roupas; Comércio de calçados;", 35)
        assert p.mercados == {"vestuario_moda"}
        assert p.confiavel

    def test_servico_da_35_e_servico_empresarial(self):
        p = perfil_especificacao("Marketing; Gestão de negócios; Publicidade;", 35)
        assert p.mercados == {"servicos_empresariais"}

    def test_venda_sem_objeto_nao_conta_como_lido(self):
        p = perfil_especificacao("Comercialização de produtos;", 35)
        assert p.mercados == {"varejo_geral"}
        assert not p.confiavel

    def test_canal_de_venda_nao_vira_mercado(self):
        p = perfil_especificacao("Comércio através de website de cosméticos;", 35)
        assert p.mercados == {"cosmeticos_higiene"}

    def test_exceto_corta_o_item(self):
        p = perfil_especificacao("Roupas, exceto artigos de joalheria;", 25)
        assert "joias_relogios" not in p.mercados

    def test_especificacao_ilegivel_nao_e_confiavel(self):
        assert not perfil_especificacao("Xyzw abcd; Qwer tyui;", 7).confiavel


class TestAfinidade:
    def test_jopitam_massas_x_transporte_de_cargas_sem_afinidade(self):
        am = afinidade_especificacao(MASSAS, 30, CARGAS, 39, "JOPITAM", "JOPITAM")
        assert am.confiavel
        assert am.afinidade < 0.35

    def test_entrega_de_refeicoes_x_restaurante_afins(self):
        am = afinidade_especificacao(
            "Serviços de restaurantes; Serviços de bar;", 43,
            "Entrega de refeições; Serviços de entrega de comida;", 39,
        )
        assert am.afinidade >= 0.80

    def test_armazenagem_de_roupas_x_roupas_afins(self):
        am = afinidade_especificacao(
            "Armazenagem de roupas; Transporte de vestuário;", 39, "Roupas; Camisetas;", 25,
        )
        assert am.afinidade >= 0.80

    def test_comercio_de_roupas_x_roupas_afins(self):
        am = afinidade_especificacao("Comércio de roupas;", 35, "Roupas; Calçados;", 25)
        assert am.afinidade >= 0.90

    def test_nome_indica_mercado_da_franquia(self):
        # Franquia da 35 com especificação-padrão: o nome diz o ramo.
        am = afinidade_especificacao(
            "Comercialização de produtos sob contrato de franquia;", 35,
            "Café; Chá;", 30, "CAFÉ DO PONTO", "CAFÉ",
        )
        assert am.afinidade >= 0.80

    def test_nome_nao_e_comparado_com_nome(self):
        # Os dois nomes indicam comida, mas nenhuma das especificações é de
        # comida: nome × nome não conta.
        assert mercados_nome("PIZZARIA") and mercados_nome("PIZZA")
        am = afinidade_especificacao(
            CARGAS, 39, "Assessoria jurídica; Serviços advocatícios;", 45, "PIZZARIA", "PIZZA",
        )
        assert am.afinidade < 0.35

    def test_tabela_simetrica_e_mesmo_mercado(self):
        assert afinidade_entre_mercados("alimentos", "alimentos") == 0.95
        assert afinidade_entre_mercados("alimentos", "alimentacao_servicos") == (
            afinidade_entre_mercados("alimentacao_servicos", "alimentos")
        )


@pytest.fixture
def mercados_ligados(monkeypatch):
    monkeypatch.setattr(E, "AFINIDADE_MERCADO_ATIVA", True)
    for mod in (E, S, NI):
        monkeypatch.setattr(mod, "AFINIDADE_MERCADO_SO_REDUZ", True)


def _par(spec_a, ncl_a, spec_b, ncl_b, nome_a="JOPITAM", nome_b="JOPITAM", **extra):
    return {
        "marca_base": nome_a, "ncl_base": ncl_a, "spec_base": spec_a,
        "marca_rpi": nome_b, "ncl_rpi": ncl_b, "spec_rpi": spec_b,
        "nucleo_base": nome_a.lower(), "nucleo_rpi": nome_b.lower(),
        "score_nucleo": 1.0, "score_nome": 1.0, "score_fonetico": 1.0,
        **extra,
    }


class TestCamada3:
    def test_desligada_nao_muda_nada(self, monkeypatch):
        monkeypatch.setattr(E, "AFINIDADE_MERCADO_ATIVA", False)
        assert E.camada3([_par(MASSAS, 30, CARGAS, 39)])

    def test_jopitam_sai_e_vai_para_descartados(self, mercados_ligados):
        descartados: list[dict] = []
        assert E.camada3([_par(MASSAS, 30, CARGAS, 39)], descartados=descartados) == []
        assert len(descartados) == 1
        assert descartados[0]["motivo_portao"].startswith("sem afinidade de mercado")

    def test_so_reduz_nao_aumenta_afinidade(self, mercados_ligados):
        par = _par(
            "Serviços de restaurantes;", 43, "Entrega de refeições;", 39, "ALFA", "OMEGA",
            score_nucleo=0.0,
        )
        sem = E.camada3([dict(par)], usar_mercados=False)
        com = E.camada3([dict(par)])
        if sem:
            assert com and com[0]["score_spec"] <= sem[0]["score_spec"]
        else:
            assert not com
