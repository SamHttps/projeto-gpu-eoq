"""
modelo_eoq.py - Motor matemático (SymPy) do EOQ com obsolescência tecnológica.

Este arquivo NÃO depende de FastAPI nem de Pydantic: usa só SymPy e NumPy.
Por isso ele pode ser testado e reproduzido isoladamente
(veja tests/ e validacao_referencia.py).

Modelo (variável de decisão Q = kits por pedido):

    C(Q) = D*P + (D/Q)*S + (Q/2)*(h + theta*P)

    D      demanda anual (un/ano)            P     custo unitário do kit (R$)
    S      custo fixo por pedido (R$)        h     armazenagem + seguro (R$/un/ano)
    theta  obsolescência + custo de capital (a.a.)

Domínio: Q em [q_min, q_max].
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import sympy as sp

# ---------------------------------------------------------------------------
# 1) Símbolos matemáticos (todos positivos e reais)
# ---------------------------------------------------------------------------
Q, D, P, S, h, theta = sp.symbols("Q D P S h theta", positive=True, real=True)
ARGUMENTOS = (Q, D, P, S, h, theta)


@dataclass(frozen=True)
class ModeloSimbolico:
    """Expressões simbólicas e as funções numéricas geradas a partir delas."""

    custo: sp.Expr          # C(Q)
    derivada1: sp.Expr      # C'(Q)
    derivada2: sp.Expr      # C''(Q)
    q_critico: sp.Expr      # solução de C'(Q) = 0
    custo_f: object         # C(Q, D, P, S, h, theta)       (escalares)
    custo_np: object        # idem, aceita arrays NumPy (para o gráfico)
    derivada1_f: object     # C'(Q, ...)
    derivada2_f: object     # C''(Q, ...)
    q_critico_f: object     # Q_crítico(D, P, S, h, theta)


@lru_cache(maxsize=1)
def modelo_simbolico() -> ModeloSimbolico:
    """Deriva C(Q) com SymPy. Roda uma vez só (o resultado fica em cache)."""
    custo = D * P + (D / Q) * S + (Q / 2) * (h + theta * P)
    derivada1 = sp.diff(custo, Q)
    derivada2 = sp.diff(derivada1, Q)

    raizes = [r for r in sp.solve(sp.Eq(derivada1, 0), Q) if r.is_positive]
    if not raizes:  # não deve acontecer com símbolos positivos
        raise RuntimeError("SymPy não encontrou ponto crítico positivo.")
    q_critico = raizes[0]

    return ModeloSimbolico(
        custo=custo,
        derivada1=derivada1,
        derivada2=derivada2,
        q_critico=q_critico,
        custo_f=sp.lambdify(ARGUMENTOS, custo, "math"),
        custo_np=sp.lambdify(ARGUMENTOS, custo, "numpy"),
        derivada1_f=sp.lambdify(ARGUMENTOS, derivada1, "math"),
        derivada2_f=sp.lambdify(ARGUMENTOS, derivada2, "math"),
        q_critico_f=sp.lambdify((D, P, S, h, theta), q_critico, "math"),
    )


# ---------------------------------------------------------------------------
# 2) Parâmetros de entrada
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Parametros:
    demanda_anual: float
    custo_unitario: float
    custo_pedido: float
    custo_armazenagem: float
    taxa_obsolescencia: float
    q_min: float
    q_max: float

    def validar(self) -> None:
        for nome, valor in dataclasses.asdict(self).items():
            if not math.isfinite(valor):
                raise ValueError(f"O parâmetro {nome} deve ser um número finito.")
        if self.demanda_anual <= 0:
            raise ValueError("A demanda anual (D) deve ser maior que zero.")
        if self.custo_unitario <= 0:
            raise ValueError("O custo unitário (P) deve ser maior que zero.")
        if self.custo_pedido <= 0:
            raise ValueError("O custo por pedido (S) deve ser maior que zero.")
        if self.custo_armazenagem < 0:
            raise ValueError("O custo de armazenagem (h) não pode ser negativo.")
        if self.taxa_obsolescencia < 0:
            raise ValueError("A taxa de obsolescência (theta) não pode ser negativa.")
        if self.q_min <= 0:
            raise ValueError("Q_min deve ser maior que zero.")
        if self.q_min >= self.q_max:
            raise ValueError("O limite inferior (Q_min) deve ser estritamente menor que o limite superior (Q_max).")
        if self.custo_armazenagem + self.taxa_obsolescencia * self.custo_unitario <= 0:
            raise ValueError("O custo total de manutenção de estoque (h + theta*P) deve ser maior que zero.")

    def como_tupla(self, q: float) -> tuple:
        """Argumentos na ordem (Q, D, P, S, h, theta) esperada pelas funções."""
        return (q, self.demanda_anual, self.custo_unitario, self.custo_pedido,
                self.custo_armazenagem, self.taxa_obsolescencia)

    def como_dict_simbolico(self) -> dict:
        return {
            D: self.demanda_anual, P: self.custo_unitario, S: self.custo_pedido,
            h: self.custo_armazenagem, theta: self.taxa_obsolescencia,
        }


# ---------------------------------------------------------------------------
# 3) Funções auxiliares
# ---------------------------------------------------------------------------
def q_critico_numerico(p: Parametros) -> float:
    m = modelo_simbolico()
    return float(m.q_critico_f(p.demanda_anual, p.custo_unitario, p.custo_pedido,
                               p.custo_armazenagem, p.taxa_obsolescencia))


def custo_total(p: Parametros, q: float) -> float:
    return float(modelo_simbolico().custo_f(*p.como_tupla(q)))


def limitar_ao_dominio(q: float, q_min: float, q_max: float) -> float:
    """Como C(Q) é convexa, o ótimo restrito é o ponto crítico 'empurrado' para dentro de [q_min, q_max]."""
    return min(max(q, q_min), q_max)


def melhor_inteiro(f_custo, q_real: float, q_min: float, q_max: float) -> int:
    """
    Recomendação em unidades inteiras: compara os dois inteiros vizinhos do ótimo
    contínuo (piso e teto) que estejam dentro do domínio e devolve o de menor custo.
    """
    menor_inteiro = math.ceil(q_min)
    maior_inteiro = math.floor(q_max)
    if menor_inteiro > maior_inteiro:
        raise ValueError("Não existe quantidade inteira dentro de [Q_min, Q_max].")
    candidatos = {c for c in (math.floor(q_real), math.ceil(q_real))
                  if menor_inteiro <= c <= maior_inteiro}
    if not candidatos:  # defensivo
        candidatos = {min(max(round(q_real), menor_inteiro), maior_inteiro)}
    return min(sorted(candidatos), key=f_custo)


# ---------------------------------------------------------------------------
# 4) Análise de sensibilidade
# ---------------------------------------------------------------------------
FATORES_SENSIBILIDADE = (0.7, 0.85, 1.0, 1.15, 1.3)

_PARAMETROS_SENSIBILIDADE = (
    ("demanda_anual", "Demanda anual (D)"),
    ("custo_pedido", "Custo por pedido (S)"),
    ("custo_unitario", "Custo unitário (P)"),
    ("custo_armazenagem", "Armazenagem (h)"),
    ("taxa_obsolescencia", "Obsolescência (θ)"),
    ("q_max", "Capacidade máxima (Q_max)"),
)


def _otimo_restrito(p: Parametros) -> tuple[float, float]:
    q = limitar_ao_dominio(q_critico_numerico(p), p.q_min, p.q_max)
    return q, custo_total(p, q)


def _sensibilidade_theta(p: Parametros) -> list[dict]:
    """Tabela original (compatível com o front): varia só theta."""
    linhas = []
    for fator in FATORES_SENSIBILIDADE:
        p2 = dataclasses.replace(p, taxa_obsolescencia=p.taxa_obsolescencia * fator)
        q, c = _otimo_restrito(p2)
        linhas.append({
            "variacao_theta_pct": round((fator - 1.0) * 100, 1),
            "theta_aplicado": round(p2.taxa_obsolescencia * 100, 2),
            "q_otimo": round(q, 2),
            "custo_total": round(c, 2),
        })
    return linhas


def _sensibilidade_parametros(p: Parametros) -> list[dict]:
    """Varia, um de cada vez, cada parâmetro em -30%, -15%, 0, +15%, +30%.
    Variações que tornam os parâmetros inválidos (ex.: Q_max abaixo de Q_min) são puladas."""
    linhas = []
    for campo, rotulo in _PARAMETROS_SENSIBILIDADE:
        for fator in FATORES_SENSIBILIDADE:
            valor = getattr(p, campo) * fator
            try:
                p2 = dataclasses.replace(p, **{campo: valor})
                p2.validar()
            except ValueError:
                continue
            q, c = _otimo_restrito(p2)
            linhas.append({
                "parametro": rotulo,
                "campo": campo,
                "variacao_pct": round((fator - 1.0) * 100, 1),
                "valor_aplicado": round(valor, 4),
                "q_otimo": round(q, 2),
                "custo_total": round(c, 2),
                "custo_logistico": round(c - p2.demanda_anual * p2.custo_unitario, 2),
            })
    return linhas


# ---------------------------------------------------------------------------
# 5) Função principal
# ---------------------------------------------------------------------------
def resolver_modelo(demanda_anual: float, custo_unitario: float, custo_pedido: float,
                    custo_armazenagem: float, taxa_obsolescencia: float,
                    q_min: float, q_max: float) -> dict:
    """Resolve o problema: derivadas, ponto crítico, fronteiras, inteiro ótimo e sensibilidade."""
    p = Parametros(demanda_anual, custo_unitario, custo_pedido, custo_armazenagem,
                   taxa_obsolescencia, q_min, q_max)
    p.validar()
    m = modelo_simbolico()
    subs = p.como_dict_simbolico()

    # --- Primeira e segunda derivadas no ponto crítico -------------------
    q_critico = q_critico_numerico(p)
    primeira_no_critico = float(m.derivada1_f(*p.como_tupla(q_critico)))
    segunda_no_critico = float(m.derivada2_f(*p.como_tupla(q_critico)))

    # --- Fronteiras e escolha do ótimo restrito --------------------------
    custo_q_min = custo_total(p, p.q_min)
    custo_q_max = custo_total(p, p.q_max)

    if p.q_min <= q_critico <= p.q_max:
        q_otimo = q_critico
        status_fronteira = "Ponto Interior (Ótimo Global Irrestrito dentro da capacidade)"
    elif q_critico < p.q_min:
        q_otimo = p.q_min
        status_fronteira = f"Fronteira Inferior Atingida (Q*={q_critico:.1f} < MOQ={p.q_min:.0f})"
    else:
        q_otimo = p.q_max
        status_fronteira = f"Fronteira Superior Atingida (Q*={q_critico:.1f} > Cofre={p.q_max:.0f})"

    custo_otimo = custo_total(p, q_otimo)
    custo_aquisicao = p.demanda_anual * p.custo_unitario
    custo_logistico = custo_otimo - custo_aquisicao
    pedidos_ano = p.demanda_anual / q_otimo
    ciclo_dias = 365.0 / pedidos_ano

    # --- Recomendação em unidades inteiras -------------------------------
    f_custo = lambda q: custo_total(p, q)  # noqa: E731
    q_inteiro = melhor_inteiro(f_custo, q_otimo, p.q_min, p.q_max)
    candidatos_inteiros = sorted({
        c for c in (math.floor(q_otimo), math.ceil(q_otimo))
        if math.ceil(p.q_min) <= c <= math.floor(p.q_max)
    })
    candidatos = [{"q": c, "custo": round(f_custo(c), 2)} for c in candidatos_inteiros]

    # --- Dados para o gráfico -------------------------------------------
    q_plot_min = max(10.0, min(p.q_min * 0.7, q_otimo * 0.4))
    q_plot_max = max(p.q_max * 1.15, q_otimo * 1.8)
    q_vals = np.linspace(q_plot_min, q_plot_max, 60)
    c_vals = m.custo_np(q_vals, p.demanda_anual, p.custo_unitario, p.custo_pedido,
                        p.custo_armazenagem, p.taxa_obsolescencia)

    # --- Comparação com a política empírica (compra mensal) --------------
    q_mensal = limitar_ao_dominio(p.demanda_anual / 12.0, p.q_min, p.q_max)
    custo_mensal = custo_total(p, q_mensal)
    custo_logistico_mensal = custo_mensal - custo_aquisicao
    economia = custo_mensal - custo_otimo
    economia_pct = (economia / custo_logistico_mensal * 100) if custo_logistico_mensal > 0 else 0.0

    C_num = m.custo.subs(subs)
    dC_num = m.derivada1.subs(subs)
    d2C_num = m.derivada2.subs(subs)

    return {
        "equacoes_latex": {
            "funcao_objetivo": sp.latex(m.custo),
            "primeira_derivada": sp.latex(m.derivada1),
            "segunda_derivada": sp.latex(m.derivada2),
            "formula_ponto_critico": sp.latex(m.q_critico),
            "funcao_instanciada": sp.latex(sp.N(C_num, 4)),
            "primeira_derivada_instanciada": sp.latex(sp.N(dC_num, 4)),
            "segunda_derivada_instanciada": sp.latex(sp.N(d2C_num, 4)),
        },
        "resultados": {
            "q_critico_irrestrito": round(q_critico, 2),
            "q_otimo_recomendado": round(q_otimo, 2),
            "q_otimo_inteiro": int(q_inteiro),
            "custo_total_inteiro": round(f_custo(q_inteiro), 2),
            "candidatos_inteiros": candidatos,
            "primeira_derivada_valor": round(primeira_no_critico, 6),
            "segunda_derivada_valor": round(segunda_no_critico, 6),
            "concavidade": "Estritamente Convexa (C''(Q) > 0) -> Mínimo Global Garantido",
            "status_fronteira": status_fronteira,
            "custo_q_min": round(custo_q_min, 2),
            "custo_q_max": round(custo_q_max, 2),
            "custo_total_otimo": round(custo_otimo, 2),
            "custo_logistico_otimo": round(custo_logistico, 2),
            "custo_aquisicao_anual": round(custo_aquisicao, 2),
            "pedidos_por_ano": round(pedidos_ano, 2),
            "intervalo_dias": round(ciclo_dias, 1),
            "comparacao_pedido_mensal": {
                "q_mensal": round(q_mensal, 2),
                "custo_mensal": round(custo_mensal, 2),
                "custo_logistico_mensal": round(custo_logistico_mensal, 2),
                "economia_anual_estimada": round(economia, 2),
                "economia_percentual_logistica": round(economia_pct, 2),
            },
        },
        "grafico": {
            "q_values": [round(float(x), 2) for x in q_vals],
            "c_values": [round(float(y), 2) for y in c_vals],
        },
        "sensibilidade": _sensibilidade_theta(p),
        "sensibilidade_parametros": _sensibilidade_parametros(p),
    }
