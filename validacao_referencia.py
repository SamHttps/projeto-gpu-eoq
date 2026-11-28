"""
validacao_referencia.py - Compara o motor SymPy com referências INDEPENDENTES.

Para cada cenário de exemplos/cenarios_exemplo.csv, o ótimo calculado por derivadas
(SymPy) é conferido por quatro caminhos que não usam derivadas simbólicas:

  1. Fórmula fechada de Harris (1913):  Q = raiz(2*D*S / (h + theta*P)), limitada ao domínio.
  2. Busca em grade: avalia C(Q) em 400.001 pontos de [Q_min, Q_max] e pega o menor.
  3. Seção áurea: método numérico de minimização que só compara valores de C(Q).
  4. Enumeração dos inteiros: testa TODO inteiro do domínio e pega o de menor custo.

Uso:
    python validacao_referencia.py             # imprime a tabela
    python validacao_referencia.py --salvar    # também grava docs/resultados_validacao.md

Sai com código 1 se alguma conferência falhar.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

from importacao import ler_csv_cenarios
from modelo_eoq import resolver_modelo

RAIZ = Path(__file__).resolve().parent
CSV_EXEMPLOS = RAIZ / "exemplos" / "cenarios_exemplo.csv"
SAIDA_MD = RAIZ / "docs" / "resultados_validacao.md"


# ---------------------------------------------------------------------------
# Referências independentes (nenhuma usa SymPy nem derivadas)
# ---------------------------------------------------------------------------
def custo_logistico(q, D, P, S, h, theta):
    """Parte do custo que depende de Q (a compra D*P é constante e fica de fora)."""
    return (D / q) * S + (q / 2) * (h + theta * P)


def formula_fechada(D, P, S, h, theta, q_min, q_max):
    q = math.sqrt(2 * D * S / (h + theta * P))
    return min(max(q, q_min), q_max)


def busca_em_grade(f, a, b, n=400_001):
    qs = np.linspace(a, b, n)
    i = int(np.argmin(f(qs)))
    return float(qs[i]), float(qs[1] - qs[0])


def secao_aurea(f, a, b, tol=1e-10, max_iter=300):
    fi = (math.sqrt(5) - 1) / 2
    c, d = b - fi * (b - a), a + fi * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(max_iter):
        if abs(b - a) < tol:
            break
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - fi * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + fi * (b - a)
            fd = f(d)
    return (a + b) / 2


def melhor_inteiro_por_enumeracao(f, q_min, q_max):
    inteiros = np.arange(math.ceil(q_min), math.floor(q_max) + 1)
    return int(inteiros[int(np.argmin(f(inteiros.astype(float))))])


# ---------------------------------------------------------------------------
# Execução
# ---------------------------------------------------------------------------
def carregar_cenarios():
    texto = CSV_EXEMPLOS.read_text(encoding="utf-8")
    linhas, erros = ler_csv_cenarios(texto)
    if erros:
        raise SystemExit(f"Erros no CSV de exemplos: {erros}")
    return [campos for _, campos in linhas]


def validar_cenario(c: dict) -> dict:
    D, P, S = c["demanda_anual"], c["custo_unitario"], c["custo_pedido"]
    h, th = c["custo_armazenagem"], c["taxa_obsolescencia"]
    q_min, q_max = c.get("q_min", 50.0), c.get("q_max", 5000.0)

    r = resolver_modelo(D, P, S, h, th, q_min, q_max)["resultados"]
    q_sympy = r["q_otimo_recomendado"]

    f = lambda q: custo_logistico(q, D, P, S, h, th)  # noqa: E731
    q_formula = formula_fechada(D, P, S, h, th, q_min, q_max)
    q_grade, passo = busca_em_grade(f, q_min, q_max)
    q_aurea = secao_aurea(f, q_min, q_max)
    q_inteiro_ref = melhor_inteiro_por_enumeracao(f, q_min, q_max)

    # O motor arredonda Q* para 2 casas, então a tolerância tem esse piso.
    tol_formula = 0.006
    tol_grade = max(2 * passo, 0.006)
    tol_aurea = 0.01
    checagens = {
        "fórmula fechada": abs(q_sympy - q_formula) <= tol_formula,
        "busca em grade": abs(q_sympy - q_grade) <= tol_grade,
        "seção áurea": abs(q_sympy - q_aurea) <= tol_aurea,
        "inteiro (enumeração)": r["q_otimo_inteiro"] == q_inteiro_ref,
    }
    regime = ("interior" if "Interior" in r["status_fronteira"]
              else "fronteira inferior (MOQ)" if "Inferior" in r["status_fronteira"]
              else "fronteira superior (cofre)")
    return {
        "nome": c.get("cenario_nome", "(sem nome)"),
        "regime": regime,
        "q_critico": r["q_critico_irrestrito"],
        "q_sympy": q_sympy, "q_formula": q_formula, "q_grade": q_grade, "q_aurea": q_aurea,
        "inteiro_sympy": r["q_otimo_inteiro"], "inteiro_ref": q_inteiro_ref,
        "custo_total": r["custo_total_otimo"],
        "checagens": checagens,
        "ok": all(checagens.values()),
    }


def formatar_tabela(resultados) -> str:
    linhas = [
        "| Cenário | Regime | Q crítico | Q* SymPy | Fórmula | Grade | Áurea | Inteiro SymPy / ref. | Conferência |",
        "|---|---|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for r in resultados:
        linhas.append(
            f"| {r['nome']} | {r['regime']} | {r['q_critico']:.2f} | {r['q_sympy']:.2f} | "
            f"{r['q_formula']:.2f} | {r['q_grade']:.2f} | {r['q_aurea']:.2f} | "
            f"{r['inteiro_sympy']} / {r['inteiro_ref']} | {'OK' if r['ok'] else 'FALHOU'} |"
        )
    return "\n".join(linhas)


def main(argv) -> int:
    resultados = [validar_cenario(c) for c in carregar_cenarios()]
    tabela = formatar_tabela(resultados)
    print(tabela)
    todos_ok = all(r["ok"] for r in resultados)
    print("\nTODAS AS CONFERÊNCIAS PASSARAM." if todos_ok else "\nHÁ CONFERÊNCIAS QUE FALHARAM.")

    if "--salvar" in argv:
        texto = (
            "# Resultados da validação contra referências independentes\n\n"
            "Gerado por `python validacao_referencia.py --salvar`. "
            "**Os cenários são hipotéticos** (veja `exemplos/cenarios_exemplo.csv`).\n\n"
            "Cada Q* calculado por derivadas (SymPy) é comparado com: fórmula fechada de Harris "
            "(limitada ao domínio), busca em grade (400.001 pontos), seção áurea e enumeração de "
            "todos os inteiros do domínio. Q em kits por pedido.\n\n"
            + tabela + "\n\n"
            + ("Resultado: **todas as conferências passaram.**\n" if todos_ok
               else "Resultado: **há conferências que falharam.**\n")
        )
        SAIDA_MD.parent.mkdir(exist_ok=True)
        SAIDA_MD.write_text(texto, encoding="utf-8")
        print(f"\nArquivo gravado: {SAIDA_MD.relative_to(RAIZ)}")
    return 0 if todos_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
