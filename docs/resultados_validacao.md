# Resultados da validação contra referências independentes

Gerado por `python validacao_referencia.py --salvar`. **Os cenários são hipotéticos** (veja `exemplos/cenarios_exemplo.csv`).

Cada Q* calculado por derivadas (SymPy) é comparado com: fórmula fechada de Harris (limitada ao domínio), busca em grade (400.001 pontos), seção áurea e enumeração de todos os inteiros do domínio. Q em kits por pedido.

| Cenário | Regime | Q crítico | Q* SymPy | Fórmula | Grade | Áurea | Inteiro SymPy / ref. | Conferência |
|---|---|---:|---:|---:|---:|---:|---:|:---:|
| Base RTX-5080 (hipotético) | interior | 1221.65 | 1221.65 | 1221.65 | 1221.65 | 1221.65 | 1222 / 1222 | OK |
| Pedido de baixo custo (hipotético) | interior | 635.11 | 635.11 | 635.11 | 635.11 | 635.11 | 635 / 635 | OK |
| Obsolescência alta (hipotético) | interior | 806.57 | 806.57 | 806.57 | 806.57 | 806.57 | 807 / 807 | OK |
| Demanda baixa (hipotético) | interior | 431.92 | 431.92 | 431.92 | 431.92 | 431.92 | 432 / 432 | OK |
| MOQ ativo - fronteira inferior (hipotético) | fronteira inferior (MOQ) | 1221.65 | 2000.00 | 2000.00 | 2000.00 | 2000.00 | 2000 / 2000 | OK |
| Cofre ativo - fronteira superior (hipotético) | fronteira superior (cofre) | 1221.65 | 800.00 | 800.00 | 800.00 | 800.00 | 800 / 800 | OK |

Resultado: **todas as conferências passaram.**
