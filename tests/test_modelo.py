"""Testes matemáticos do motor (modelo_eoq.py). Não precisam de FastAPI."""
import math
import random

import pytest

from modelo_eoq import Parametros, custo_total, melhor_inteiro, q_critico_numerico, resolver_modelo
from validacao_referencia import (
    busca_em_grade, custo_logistico, formula_fechada,
    melhor_inteiro_por_enumeracao, secao_aurea,
)

BASE = dict(demanda_anual=24000, custo_unitario=2200, custo_pedido=18500,
            custo_armazenagem=45, taxa_obsolescencia=0.25)


def resolver(q_min=50, q_max=5000, **mudancas):
    return resolver_modelo(**{**BASE, **mudancas}, q_min=q_min, q_max=q_max)


# --- 1ª e 2ª derivadas ------------------------------------------------------
def test_ponto_critico_bate_com_formula_de_harris():
    H = 45 + 0.25 * 2200
    esperado = math.sqrt(2 * 24000 * 18500 / H)
    assert resolver()["resultados"]["q_critico_irrestrito"] == pytest.approx(esperado, abs=0.005)
    assert esperado == pytest.approx(1221.65, abs=0.005)


def test_primeira_derivada_e_zero_no_ponto_critico():
    assert resolver()["resultados"]["primeira_derivada_valor"] == pytest.approx(0, abs=1e-6)


def test_segunda_derivada_positiva_confirma_minimo():
    r = resolver()["resultados"]
    assert r["segunda_derivada_valor"] == pytest.approx(0.487045, abs=1e-6)
    assert r["segunda_derivada_valor"] > 0


def test_no_otimo_custo_de_pedido_igual_custo_de_armazenagem():
    D, S, h, th, P = 24000, 18500, 45, 0.25, 2200
    q = q_critico_numerico(Parametros(D, P, S, h, th, 50, 5000))  # precisão total (sem arredondar)
    pedido, armazenagem = D / q * S, q / 2 * (h + th * P)
    assert pedido == pytest.approx(armazenagem, rel=1e-9)
    assert pedido == pytest.approx(363441.88, abs=0.01)


def test_custo_minimo_confere_com_conta_manual():
    r = resolver()["resultados"]
    assert r["custo_total_otimo"] == pytest.approx(53526883.76, abs=0.01)
    assert r["custo_logistico_otimo"] == pytest.approx(726883.76, abs=0.01)


# --- Domínio e fronteiras ---------------------------------------------------
@pytest.mark.parametrize("q_min,q_max,q_esperado,trecho", [
    (50, 5000, 1221.65, "Interior"),
    (2000, 5000, 2000.0, "Inferior"),
    (50, 800, 800.0, "Superior"),
])
def test_tres_regimes_de_dominio(q_min, q_max, q_esperado, trecho):
    r = resolver(q_min, q_max)["resultados"]
    assert r["q_otimo_recomendado"] == pytest.approx(q_esperado, abs=0.005)
    assert trecho in r["status_fronteira"]
    assert q_min <= r["q_otimo_recomendado"] <= q_max


def test_custos_nas_fronteiras_conferem():
    r = resolver(2000, 5000)["resultados"]
    assert r["custo_q_min"] == pytest.approx(53617000.0, abs=0.01)
    assert r["custo_total_otimo"] == pytest.approx(r["custo_q_min"], abs=0.01)


# --- Quantidade inteira -----------------------------------------------------
def test_inteiro_compara_vizinhos_no_cenario_base():
    r = resolver()["resultados"]
    assert r["q_otimo_inteiro"] == 1222
    custos = {c["q"]: c["custo"] for c in r["candidatos_inteiros"]}
    assert set(custos) == {1221, 1222}
    assert custos[1222] < custos[1221]


def test_inteiro_respeita_dominio_com_limites_nao_inteiros():
    r = resolver(q_min=2000.4, q_max=5000)["resultados"]
    assert r["q_otimo_inteiro"] == 2001  # 2000 está fora do domínio


def test_sem_inteiro_no_dominio_gera_erro():
    with pytest.raises(ValueError, match="inteira"):
        melhor_inteiro(lambda q: q, 2.5, 2.3, 2.7)


def test_inteiro_vs_enumeracao_em_cenarios_aleatorios():
    rnd = random.Random(2026)
    for _ in range(150):
        q_min = rnd.uniform(10, 500)
        params = dict(
            demanda_anual=rnd.uniform(1000, 100000), custo_unitario=rnd.uniform(100, 5000),
            custo_pedido=rnd.uniform(500, 50000), custo_armazenagem=rnd.uniform(0, 200),
            taxa_obsolescencia=rnd.uniform(0.01, 1.0),
            q_min=q_min, q_max=q_min + rnd.uniform(100, 6000),
        )
        r = resolver_modelo(**params)["resultados"]
        f = lambda q: custo_logistico(q, params["demanda_anual"], params["custo_unitario"],
                                      params["custo_pedido"], params["custo_armazenagem"],
                                      params["taxa_obsolescencia"])
        ref = melhor_inteiro_por_enumeracao(f, params["q_min"], params["q_max"])
        assert r["q_otimo_inteiro"] == ref, params


# --- Referências independentes ---------------------------------------------
def test_busca_em_grade_e_secao_aurea_concordam_com_sympy():
    p = BASE
    f = lambda q: custo_logistico(q, p["demanda_anual"], p["custo_unitario"], p["custo_pedido"],
                                  p["custo_armazenagem"], p["taxa_obsolescencia"])
    q_sympy = resolver(200, 2500)["resultados"]["q_otimo_recomendado"]
    q_grade, passo = busca_em_grade(f, 200, 2500)
    assert q_sympy == pytest.approx(q_grade, abs=max(2 * passo, 0.006))
    assert q_sympy == pytest.approx(secao_aurea(f, 200, 2500), abs=0.01)
    assert q_sympy == pytest.approx(formula_fechada(24000, 2200, 18500, 45, 0.25, 200, 2500), abs=0.006)


def test_a_conferencia_nao_e_vazia_um_valor_errado_seria_detectado():
    p = BASE
    f = lambda q: custo_logistico(q, p["demanda_anual"], p["custo_unitario"], p["custo_pedido"],
                                  p["custo_armazenagem"], p["taxa_obsolescencia"])
    q_grade, _ = busca_em_grade(f, 200, 2500)
    assert abs(1300.0 - q_grade) > 50  # um Q* errado não passaria na comparação


# --- Comparação com a política mensal --------------------------------------
def test_economia_sobre_custo_logistico_e_cerca_de_11_por_cento():
    c = resolver()["resultados"]["comparacao_pedido_mensal"]
    assert c["q_mensal"] == 2000.0
    assert c["custo_logistico_mensal"] == pytest.approx(817000.0, abs=0.01)
    assert c["economia_anual_estimada"] == pytest.approx(90116.24, abs=0.01)
    assert c["economia_percentual_logistica"] == pytest.approx(11.03, abs=0.01)


# --- Sensibilidade ----------------------------------------------------------
def test_sensibilidade_theta_mantem_formato_original():
    linhas = resolver()["sensibilidade"]
    assert [l["variacao_theta_pct"] for l in linhas] == [-30.0, -15.0, 0.0, 15.0, 30.0]
    assert linhas[0]["q_otimo"] == pytest.approx(1437.05, abs=0.01)
    assert linhas[2]["q_otimo"] == pytest.approx(1221.65, abs=0.01)


def test_sensibilidade_direcao_dos_efeitos():
    linhas = resolver(q_min=10, q_max=100000)["sensibilidade_parametros"]

    def q_por(campo):
        return [l["q_otimo"] for l in linhas if l["campo"] == campo]

    assert q_por("demanda_anual") == sorted(q_por("demanda_anual"))                 # mais D -> lote maior
    assert q_por("custo_pedido") == sorted(q_por("custo_pedido"))                   # mais S -> lote maior
    assert q_por("taxa_obsolescencia") == sorted(q_por("taxa_obsolescencia"), reverse=True)  # mais theta -> menor
    assert q_por("custo_armazenagem") == sorted(q_por("custo_armazenagem"), reverse=True)
    campos = {l["campo"] for l in linhas}
    assert campos == {"demanda_anual", "custo_pedido", "custo_unitario",
                      "custo_armazenagem", "taxa_obsolescencia", "q_max"}


def test_sensibilidade_pula_variacoes_invalidas():
    # q_max = 250 e q_min = 200: reduzir q_max em 30% (175) viola q_min < q_max -> linha omitida
    linhas = resolver(q_min=200, q_max=250)["sensibilidade_parametros"]
    qmax = [l["variacao_pct"] for l in linhas if l["campo"] == "q_max"]
    assert -30.0 not in qmax and 0.0 in qmax


# --- Validação de entrada ---------------------------------------------------
@pytest.mark.parametrize("mudanca", [
    dict(demanda_anual=0), dict(demanda_anual=-5), dict(custo_unitario=0), dict(custo_pedido=-1),
    dict(custo_armazenagem=-1), dict(taxa_obsolescencia=-0.1),
    dict(custo_armazenagem=0, taxa_obsolescencia=0),
    dict(demanda_anual=float("nan")), dict(custo_pedido=float("inf")),
])
def test_entradas_invalidas_geram_erro(mudanca):
    with pytest.raises(ValueError):
        resolver(**mudanca)


def test_q_min_maior_ou_igual_a_q_max_gera_erro():
    for q_min, q_max in [(900, 100), (100, 100), (0, 100)]:
        with pytest.raises(ValueError):
            resolver(q_min=q_min, q_max=q_max)


def test_parametros_validos_passam():
    Parametros(24000, 2200, 18500, 45, 0.25, 50, 5000).validar()


def test_custo_total_funcao_auxiliar():
    p = Parametros(24000, 2200, 18500, 45, 0.25, 50, 5000)
    assert custo_total(p, 2000) == pytest.approx(53617000.0, abs=0.01)
