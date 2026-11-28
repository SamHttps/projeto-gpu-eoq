"""
importacao.py - Leitura de cenários em CSV para importação no sistema.

Formato aceito (o mesmo gerado por "Exportar CSV"; colunas extras são ignoradas):

    cenario_nome;demanda_anual;custo_unitario;custo_pedido;custo_armazenagem;taxa_obsolescencia;q_min;q_max

 - Separador: ponto e vírgula (;) ou vírgula (,), detectado pelo cabeçalho.
 - Decimais: ponto (2200.50) ou vírgula (2200,50) quando o separador é ;
 - Milhar: só é aceito junto de vírgula decimal (1.234,56). Valores como "24.000" são
   recusados por serem ambíguos (24 ou 24 mil?): escreva 24000.
 - Obrigatórias: demanda_anual, custo_unitario, custo_pedido, custo_armazenagem, taxa_obsolescencia
 - Opcionais: cenario_nome, q_min, q_max (se vazias, valem os padrões do sistema)

Este módulo só lê e converte o texto. Quem valida as regras de negócio
(valores positivos, Q_min < Q_max etc.) é o app.py (Pydantic) e o modelo_eoq.py.
"""
from __future__ import annotations

import csv
import io
import re

COLUNAS_OBRIGATORIAS = (
    "demanda_anual", "custo_unitario", "custo_pedido",
    "custo_armazenagem", "taxa_obsolescencia",
)
COLUNAS_OPCIONAIS_NUMERICAS = ("q_min", "q_max")
COLUNA_NOME = "cenario_nome"
MAX_LINHAS = 500


# Ex.: "24.000" ou "1.500.000": ponto de milhar OU decimal? Não dá para saber -> recusamos.
_PADRAO_AMBIGUO = re.compile(r"[1-9]\d{0,2}(\.\d{3})+")


def valor_ambiguo(texto: str) -> bool:
    """True para textos como '24.000' ou '45.125', que poderiam ser milhar ou decimal."""
    return bool(_PADRAO_AMBIGUO.fullmatch(texto.strip().replace(" ", "")))


def _para_float(texto: str) -> float:
    """Converte '2200.5', '2200,5' ou '1.234,56' em float. Recusa '24.000' (ambíguo)."""
    s = texto.strip().replace(" ", "")
    if valor_ambiguo(s):
        raise ValueError(
            f"valor ambíguo '{texto.strip()}': escreva sem separador de milhar (ex.: 24000) "
            "ou use vírgula decimal (ex.: 24.000,50)"
        )
    if "," in s and "." in s:      # 1.234,56  -> 1234.56
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:                 # 2200,5    -> 2200.5
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        raise ValueError(f"número inválido: '{texto.strip()}'") from None


def ler_csv_cenarios(texto: str) -> tuple[list[tuple[int, dict]], list[dict]]:
    """
    Lê o CSV e devolve (linhas_validas, erros).

    linhas_validas: lista de (numero_da_linha, dicionario_de_campos)
    erros:          lista de {"linha": n, "erro": "mensagem"} para linhas ilegíveis

    Levanta ValueError se o arquivo inteiro for inutilizável
    (vazio, sem colunas obrigatórias ou com linhas demais).
    """
    texto = texto.lstrip("\ufeff")
    if not texto.strip():
        raise ValueError("O arquivo CSV está vazio.")

    primeira_linha = texto.splitlines()[0]
    delimitador = ";" if primeira_linha.count(";") >= primeira_linha.count(",") and ";" in primeira_linha else ","

    leitor = csv.DictReader(io.StringIO(texto), delimiter=delimitador)
    cabecalho = [(c or "").strip() for c in (leitor.fieldnames or [])]
    leitor.fieldnames = cabecalho

    faltando = [c for c in COLUNAS_OBRIGATORIAS if c not in cabecalho]
    if faltando:
        raise ValueError(
            "CSV sem as colunas obrigatórias: " + ", ".join(faltando)
            + ". Colunas encontradas: " + (", ".join(cabecalho) or "nenhuma") + "."
        )

    linhas: list[tuple[int, dict]] = []
    erros: list[dict] = []
    total = 0
    for numero, registro in enumerate(leitor, start=2):  # linha 1 é o cabeçalho
        if not any((v or "").strip() for v in registro.values() if isinstance(v, str)):
            continue  # linha em branco
        total += 1
        if total > MAX_LINHAS:
            raise ValueError(f"O arquivo tem mais de {MAX_LINHAS} linhas de dados.")
        try:
            campos: dict = {}
            nome = (registro.get(COLUNA_NOME) or "").strip()
            if nome:
                campos[COLUNA_NOME] = nome
            for coluna in COLUNAS_OBRIGATORIAS:
                valor = (registro.get(coluna) or "").strip()
                if not valor:
                    raise ValueError(f"valor vazio na coluna {coluna}")
                campos[coluna] = _para_float(valor)
            for coluna in COLUNAS_OPCIONAIS_NUMERICAS:
                valor = (registro.get(coluna) or "").strip()
                if valor:
                    campos[coluna] = _para_float(valor)
            linhas.append((numero, campos))
        except ValueError as exc:
            erros.append({"linha": numero, "erro": str(exc)})
    return linhas, erros
