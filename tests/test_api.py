"""
Testes da API (FastAPI + SQLite + importação/exportação).

Precisam de: pip install -r requirements-dev.txt
Se o FastAPI ou o httpx não estiverem instalados, o arquivo inteiro é pulado.
O banco usado é temporário (veja conftest.py): seu simulacoes_gpu.db não é tocado.
"""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import app as modulo_app  # noqa: E402

cliente = TestClient(modulo_app.app)

ENTRADA = {
    "cenario_nome": "Teste automatizado",
    "demanda_anual": 24000, "custo_unitario": 2200, "custo_pedido": 18500,
    "custo_armazenagem": 45, "taxa_obsolescencia": 0.25, "q_min": 200, "q_max": 2500,
}
CAB = ("cenario_nome;demanda_anual;custo_unitario;custo_pedido;"
       "custo_armazenagem;taxa_obsolescencia;q_min;q_max")


def _importar(texto: str):
    return cliente.post("/api/importar-csv", content=texto.encode("utf-8"),
                        headers={"Content-Type": "text/csv; charset=utf-8"})


def test_pagina_inicial_serve_o_front():
    r = cliente.get("/")
    assert r.status_code == 200 and "Amazonas GPU Tech" in r.text


def test_otimizar_devolve_resultado_e_grava_no_historico():
    r = cliente.post("/api/otimizar", json=ENTRADA)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["resultados"]["q_otimo_inteiro"] == 1222
    assert corpo["resultados"]["q_otimo_recomendado"] == pytest.approx(1221.65, abs=0.005)
    assert "sensibilidade_parametros" in corpo and "equacoes_latex" in corpo

    historico = cliente.get("/api/historico").json()
    assert corpo["id"] in [linha["id"] for linha in historico]


def test_dominio_invalido_e_recusado_com_mensagem():
    r = cliente.post("/api/otimizar", json={**ENTRADA, "q_min": 900, "q_max": 100})
    assert r.status_code == 422
    assert "Q_min" in str(r.json()["detail"])


@pytest.mark.parametrize("campo,valor", [
    ("demanda_anual", 0), ("custo_pedido", -3), ("taxa_obsolescencia", 9), ("cenario_nome", "ab"),
])
def test_campos_fora_das_regras_sao_recusados(campo, valor):
    assert cliente.post("/api/otimizar", json={**ENTRADA, campo: valor}).status_code == 422


def test_campo_obrigatorio_ausente():
    sem_demanda = {k: v for k, v in ENTRADA.items() if k != "demanda_anual"}
    assert cliente.post("/api/otimizar", json=sem_demanda).status_code == 422


def test_historico_respeita_limite():
    assert cliente.get("/api/historico?limit=0").status_code == 422
    assert len(cliente.get("/api/historico?limit=1").json()) <= 1


def test_deletar_simulacao_e_404_para_id_inexistente():
    sim_id = cliente.post("/api/otimizar", json=ENTRADA).json()["id"]
    assert cliente.delete(f"/api/historico/{sim_id}").status_code == 200
    assert cliente.delete(f"/api/historico/{sim_id}").status_code == 404


def test_exportar_csv_tem_cabecalho_e_bom_para_excel():
    cliente.post("/api/otimizar", json=ENTRADA)
    r = cliente.get("/api/exportar-csv")
    assert r.status_code == 200
    assert r.content.startswith(b"\xef\xbb\xbf")
    assert "cenario_nome;demanda_anual" in r.text


def test_exportar_e_importar_ida_e_volta():
    cliente.post("/api/otimizar", json=ENTRADA)
    exportado = cliente.get("/api/exportar-csv").content.decode("utf-8-sig")
    linhas_de_dados = len(exportado.strip().splitlines()) - 1
    r = _importar(exportado)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["importadas"] == linhas_de_dados and corpo["com_erro"] == 0


def test_importacao_parcial_lista_as_linhas_com_erro():
    texto = (CAB + "\nBoa;24000;2200;18500;45;0.25;200;2500\n"
             "Dominio ruim;24000;2200;18500;45;0.25;900;100\n"
             "Texto no numero;abc;2200;18500;45;0.25;200;2500\n")
    r = _importar(texto)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["importadas"] == 1 and corpo["com_erro"] == 2
    assert [e["linha"] for e in corpo["erros"]] == [3, 4]


def test_importacao_sem_nenhuma_linha_valida_retorna_400():
    r = _importar(CAB + "\nRuim;abc;2200;18500;45;0.25;200;2500\n")
    assert r.status_code == 400 and "Nenhuma linha válida" in r.json()["detail"]


def test_importacao_de_arquivo_sem_colunas_obrigatorias():
    r = _importar("a;b\n1;2\n")
    assert r.status_code == 400 and "colunas obrigatórias" in r.json()["detail"]


def test_importacao_exige_utf8():
    r = cliente.post("/api/importar-csv", content="nome;x\nÁ;1".encode("latin-1"),
                     headers={"Content-Type": "text/csv"})
    assert r.status_code == 400 and "UTF-8" in r.json()["detail"]


def test_ida_e_volta_com_valor_de_tres_casas_decimais():
    # 45.125 poderia ser lido como milhar; o export escreve 45.1250 para evitar isso.
    cliente.post("/api/otimizar", json={**ENTRADA, "custo_armazenagem": 45.125})
    exportado = cliente.get("/api/exportar-csv").content.decode("utf-8-sig")
    assert "45.1250" in exportado
    corpo = _importar(exportado).json()
    assert corpo["com_erro"] == 0
