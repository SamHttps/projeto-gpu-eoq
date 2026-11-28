"""Testes da leitura de CSV (importacao.py). Não precisam de FastAPI."""
import pytest

from importacao import MAX_LINHAS, ler_csv_cenarios, valor_ambiguo

CAB = "cenario_nome;demanda_anual;custo_unitario;custo_pedido;custo_armazenagem;taxa_obsolescencia;q_min;q_max"


def test_le_arquivo_valido_com_ponto_decimal():
    linhas, erros = ler_csv_cenarios(CAB + "\nTeste A;24000;2200.50;18500;45;0.25;200;2500\n")
    assert erros == []
    assert linhas == [(2, {
        "cenario_nome": "Teste A", "demanda_anual": 24000.0, "custo_unitario": 2200.5,
        "custo_pedido": 18500.0, "custo_armazenagem": 45.0, "taxa_obsolescencia": 0.25,
        "q_min": 200.0, "q_max": 2500.0})]


def test_aceita_virgula_decimal_e_milhar_brasileiro():
    linhas, _ = ler_csv_cenarios(CAB + "\nTeste B;24000;2.200,50;18500;45;0,25;200;2500\n")
    campos = linhas[0][1]
    assert campos["demanda_anual"] == 24000.0
    assert campos["custo_unitario"] == 2200.5
    assert campos["taxa_obsolescencia"] == 0.25


def test_recusa_valor_ambiguo_com_ponto_de_milhar():
    # "24.000" poderia ser 24 ou 24 mil: melhor recusar do que calcular com o valor errado.
    linhas, erros = ler_csv_cenarios(CAB + "\nAmbiguo;24.000;2200;18500;45;0.25;200;2500\n")
    assert linhas == [] and "ambíguo" in erros[0]["erro"]


def test_decimal_com_tres_casas_iniciado_em_zero_nao_e_ambiguo():
    linhas, erros = ler_csv_cenarios(CAB + "\nTaxa;24000;2200;18500;45;0.250;200;2500\n")
    assert erros == [] and linhas[0][1]["taxa_obsolescencia"] == 0.25


def test_aceita_bom_e_separador_virgula():
    texto = "\ufeffdemanda_anual,custo_unitario,custo_pedido,custo_armazenagem,taxa_obsolescencia\n24000,2200,18500,45,0.25\n"
    linhas, erros = ler_csv_cenarios(texto)
    assert erros == [] and linhas[0][1]["demanda_anual"] == 24000.0
    assert "cenario_nome" not in linhas[0][1]  # opcional: o app usa o nome padrão


def test_colunas_extras_do_export_sao_ignoradas():
    texto = ("id;data_hora;cenario_nome;demanda_anual;custo_unitario;custo_pedido;custo_armazenagem;"
             "taxa_obsolescencia;q_min;q_max;q_otimo_recomendado\n"
             "7;2026-11-25 22:43:22;Do histórico;24000;2200;18500;45;0.25;200;2500;1221.65\n")
    linhas, erros = ler_csv_cenarios(texto)
    assert erros == [] and "q_otimo_recomendado" not in linhas[0][1] and "id" not in linhas[0][1]


def test_linha_com_erro_nao_bloqueia_as_demais():
    texto = CAB + "\nOK 1;24000;2200;18500;45;0.25;200;2500\nRuim;abc;2200;18500;45;0.25;200;2500\nOK 2;3000;2200;18500;45;0.25;200;2500\n"
    linhas, erros = ler_csv_cenarios(texto)
    assert [n for n, _ in linhas] == [2, 4]
    assert erros == [{"linha": 3, "erro": "número inválido: 'abc'"}]


def test_valor_obrigatorio_vazio_vira_erro_da_linha():
    linhas, erros = ler_csv_cenarios(CAB + "\nSem custo;24000;;18500;45;0.25;200;2500\n")
    assert linhas == [] and "custo_unitario" in erros[0]["erro"]


def test_ignora_linhas_em_branco():
    linhas, erros = ler_csv_cenarios(CAB + "\n\nA;24000;2200;18500;45;0.25;200;2500\n\n")
    assert len(linhas) == 1 and erros == []


@pytest.mark.parametrize("texto,trecho", [
    ("", "vazio"),
    ("   \n", "vazio"),
    ("nome;valor\nA;1\n", "colunas obrigatórias"),
])
def test_arquivos_inutilizaveis_levantam_erro(texto, trecho):
    with pytest.raises(ValueError, match=trecho):
        ler_csv_cenarios(texto)


def test_limite_de_linhas():
    linha = "X;24000;2200;18500;45;0.25;200;2500\n"
    with pytest.raises(ValueError, match="mais de"):
        ler_csv_cenarios(CAB + "\n" + linha * (MAX_LINHAS + 1))


def test_csv_de_exemplo_do_projeto_e_legivel():
    from validacao_referencia import CSV_EXEMPLOS
    linhas, erros = ler_csv_cenarios(CSV_EXEMPLOS.read_text(encoding="utf-8"))
    assert erros == [] and len(linhas) == 6


@pytest.mark.parametrize("texto,esperado", [
    ("24.000", True), ("45.125", True), ("1.500.000", True),
    ("24000", False), ("45.1250", False), ("0.250", False), ("2200.5", False), ("1.234,56", False),
])
def test_valor_ambiguo(texto, esperado):
    assert valor_ambiguo(texto) is esperado
