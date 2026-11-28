# Amazonas GPU Tech — Otimizador de Lote Econômico de Compra (EOQ) com Obsolescência Tecnológica

Sistema full stack de apoio à decisão logística desenvolvido para a disciplina **Resolução Diferencial de Problemas** (Curso de Ciência da Computação — CESUPA, Prof. Pedro Girotto). A aplicação utiliza **Cálculo Diferencial** e computação simbólica (**SymPy**) para determinar o tamanho ótimo de lotes de importação de semicondutores (GPUs e memórias GDDR), minimizando custos anuais de pedido, armazenagem climatizada e perda por obsolescência tecnológica.

> **Aviso sobre os dados:** a empresa "Amazonas GPU Tech", a persona e **todos os valores numéricos de exemplo são hipotéticos**, criados para fins acadêmicos. Nenhum deles vem de dados reais de uma empresa (veja a seção [4](#4-natureza-dos-dados-e-hipóteses-do-modelo)).

## Sumário

1. [Contexto científico e recorte do problema](#1-contexto-científico-e-recorte-do-problema)
2. [Persona e cenário de uso](#2-persona-e-cenário-de-uso)
3. [Modelagem matemática](#3-modelagem-matemática)
4. [Natureza dos dados e hipóteses do modelo](#4-natureza-dos-dados-e-hipóteses-do-modelo)
5. [Requisitos](#5-requisitos)
6. [Instalação e execução](#6-instalação-e-execução)
7. [Como usar (interface e API) e exemplos](#7-como-usar-interface-e-api-e-exemplos)
8. [Estrutura do projeto e do banco de dados](#8-estrutura-do-projeto-e-do-banco-de-dados)
9. [Reproduzindo os experimentos com SymPy](#9-reproduzindo-os-experimentos-com-sympy)
10. [Importar e exportar dados](#10-importar-e-exportar-dados)
11. [Testes e validação](#11-testes-e-validação)
12. [Limitações e trabalhos futuros](#12-limitações-e-trabalhos-futuros)
13. [Licença](#13-licença)
14. [Referências](#14-referências)

---

## 1. Contexto científico e recorte do problema

A modelagem matemática parte da literatura de gestão de estoques e cadeias de suprimentos:

- **Artigo principal:** ALNAHHAL, M.; AYLAK, B. L.; AL HAZZA, M.; SAKHRIEH, A. _Economic Order Quantity: A State-of-the-Art in the Era of Uncertain Supply Chains_. _Sustainability_ (MDPI), v. 16, n. 14, art. 5965, 2024. DOI: [10.3390/su16145965](https://doi.org/10.3390/su16145965).
- **Artigo fundador:** HARRIS, F. W. _How Many Parts to Make at Once_. _Factory, The Magazine of Management_, v. 10, n. 2, p. 135–136, 1913. <!-- ATENÇÃO: conferir a paginação na fonte original antes da entrega. -->

O artigo de 2024 é uma revisão sobre o EOQ em cadeias de suprimentos incertas. Ele **contextualiza** o problema (por exemplo, restrições como o lote mínimo imposto pelo fornecedor); **não é a fonte** do recorte de GPUs nem da taxa de obsolescência usados aqui, que são escolhas de modelagem do autor deste projeto.

**Recorte aplicado:** na indústria de placas de vídeo, componentes críticos têm alto valor agregado e depreciam rápido com o lançamento de novas arquiteturas. O modelo adapta o Lote Econômico de Compra (EOQ) clássico incorporando uma taxa anual de obsolescência e custo de capital ($\theta$) sobre o valor unitário do kit ($P$), sujeito às restrições físicas de pedido mínimo do fornecedor ($Q_{\min}$) e capacidade máxima do cofre climatizado da fábrica ($Q_{\max}$).

**Sobre a originalidade:** o modelo é o EOQ clássico de Harris (1913) com custo de manutenção do estoque $H = h + \theta \cdot P$ e restrições de domínio. A contribuição do projeto está na aplicação ao caso das GPUs, na análise completa de pontos críticos e fronteiras com derivadas, na sensibilidade, e no sistema que torna tudo reprodutível.

---

## 2. Persona e cenário de uso

- **Persona:** **Carlos Mendes**, 38 anos, Gerente de Supply Chain da **Amazonas GPU Tech** (planta industrial de montagem de placas de vídeo — empresa fictícia).
- **Dor / Problema:** comprar lotes pequenos com muita frequência eleva os gastos com frete aéreo internacional e desembaraço aduaneiro ($S$). Por outro lado, compras volumosas imobilizam capital de giro, lotam o cofre antiestático ($Q_{\max}$) e expõem o estoque ao risco de desvalorização tecnológica ($\theta$).
- **Métricas de sucesso:** redução do custo logístico total anual em relação à política empírica atual (compras mensais fixas) e garantia matemática de viabilidade física de armazenagem.

---

## 3. Modelagem matemática

### 3.1. Variável de decisão e domínio

- **Variável de decisão:** $Q \in \mathbb{R}_{>0}$ (quantidade de kits GPU + VRAM adquiridos por pedido de importação).
- **Domínio restrito:** $Q \in [Q_{\min}, Q_{\max}]$, onde $Q_{\min}$ é o MOQ (_Minimum Order Quantity_) do fabricante e $Q_{\max}$ é o limite físico do cofre climatizado.
- A derivada exige $Q$ contínuo; a recomendação final é **inteira** (seção 3.4).

### 3.2. Função objetivo — custo total anual $C(Q)$

$$C(Q) = \underbrace{D \cdot P}_{\text{Aquisição}} + \underbrace{\frac{D}{Q} \cdot S}_{\text{Pedidos e Aduana}} + \underbrace{\frac{Q}{2} \cdot (h + \theta \cdot P)}_{\text{Armazenagem + Obsolescência}}$$

| Símbolo | Significado | Unidade |
|---|---|---|
| $D$ | demanda anual de placas | unidades/ano |
| $P$ | custo unitário do kit de componentes | R$ |
| $S$ | custo fixo por pedido de importação (frete aéreo, desembaraço) | R$/pedido |
| $h$ | custo físico anual de armazenagem climatizada e seguro por unidade | R$/unidade/ano |
| $\theta$ | taxa anual de obsolescência tecnológica e custo de oportunidade do capital | fração a.a. (0,25 = 25%) |

**De onde vem cada termo:** o estoque cai linearmente de $Q$ até $0$ entre pedidos, então o estoque médio é $Q/2$ e o custo de mantê-lo é $\frac{Q}{2}(h+\theta P)$; são feitos $D/Q$ pedidos por ano, cada um custando $S$; a compra $D \cdot P$ não depende de $Q$.

### 3.3. Critérios de otimização (1ª e 2ª derivadas)

1. **Ponto crítico ($C'(Q) = 0$):**
   $$C'(Q) = -\frac{D \cdot S}{Q^2} + \frac{h + \theta \cdot P}{2} = 0 \implies Q_{\text{crítico}} = \sqrt{\frac{2 \cdot D \cdot S}{h + \theta \cdot P}}$$

2. **Teste da segunda derivada (concavidade):**
   $$C''(Q) = \frac{2 \cdot D \cdot S}{Q^3}$$
   Como $D > 0$, $S > 0$ e $Q > 0$, tem-se $C''(Q) > 0$ em todo o domínio. Logo, $C(Q)$ é **estritamente convexa** e $Q_{\text{crítico}}$ é um **mínimo global**.

3. **Análise de fronteira:** como $C$ é convexa, o ótimo restrito é o ponto crítico "empurrado" para dentro do domínio:
   - Se $Q_{\min} \le Q_{\text{crítico}} \le Q_{\max}$, então $Q^* = Q_{\text{crítico}}$ (ponto interior).
   - Se $Q_{\text{crítico}} < Q_{\min}$, então $Q^* = Q_{\min}$ (fronteira inferior: o MOQ do fornecedor "manda").
   - Se $Q_{\text{crítico}} > Q_{\max}$, então $Q^* = Q_{\max}$ (fronteira superior: o cofre "manda").

   O sistema também calcula e exibe $C(Q_{\min})$ e $C(Q_{\max})$.

### 3.4. Quantidade inteira

Não se compram frações de kit. Depois de achar $Q^*$ contínuo, o sistema compara o custo dos dois inteiros vizinhos, $\lfloor Q^* \rfloor$ e $\lceil Q^* \rceil$, que estejam dentro de $[Q_{\min}, Q_{\max}]$, e recomenda o de menor custo. No cenário base: $Q^* = 1221{,}65$; $C(1221) \approx$ R$ 53.526.883,86 e $C(1222) \approx$ R$ 53.526.883,79, logo a recomendação é **1.222 kits**.

### 3.5. Sensibilidade

O sistema mostra duas tabelas: (a) a variação de $\theta$ em ±15% e ±30%; (b) a variação, **um de cada vez**, de $D$, $S$, $P$, $h$, $\theta$ e $Q_{\max}$ nos mesmos percentuais, com $Q^*$ e custo logístico resultantes.

### 3.6. Comparação com a política atual

A política empírica de Carlos é comprar mensalmente ($Q = D/12$, limitado ao domínio). O sistema compara os custos e informa a economia absoluta e **o percentual sobre o custo logístico** (a parte do custo que a decisão de lote realmente afeta; a compra $D \cdot P$ é igual nas duas políticas).

---

## 4. Natureza dos dados e hipóteses do modelo

**Dados.** Todos os valores usados (por exemplo $D = 24.000$, $P = $ R$ 2.200, $S = $ R$ 18.500, $h = $ R$ 45, $\theta = 25\%$) são **hipotéticos**, escolhidos para ter ordem de grandeza plausível. **Não há dados reais de empresa neste repositório.** Os cenários de teste estão em `exemplos/cenarios_exemplo.csv` e todos têm "(hipotético)" no nome. Para usar dados reais, basta preencher o formulário ou importar um CSV no mesmo formato (seção 10).

**Hipóteses do modelo (clássicas do EOQ):**

1. Demanda anual $D$ constante e conhecida (determinística).
2. Reposição instantânea (sem prazo de entrega nem estoque de segurança).
3. Não há falta de estoque (sem pedidos pendentes).
4. Custo unitário $P$ constante, sem desconto por quantidade.
5. Custo de manutenção proporcional ao estoque médio $Q/2$.
6. $\theta$ resume obsolescência e custo de capital numa taxa única sobre o valor do estoque médio.
7. Todos os pedidos têm o mesmo tamanho $Q$.

---

## 5. Requisitos

- **Python 3.11** (versão usada no desenvolvimento; 3.10 a 3.12 devem funcionar).
- Dependências Python (fixadas em `requirements.txt`): FastAPI, Uvicorn, SymPy, NumPy, Pydantic.
- Para os testes: `requirements-dev.txt` (acrescenta pytest e httpx).
- **Navegador com acesso à internet:** a interface carrega React, Tailwind, Babel, Chart.js e MathJax por CDN. Sem internet, a API funciona, mas a página não renderiza.

---

## 6. Instalação e execução

```bash
# 1) Baixe o projeto
git clone https://github.com/SamHttps/projeto-gpu-eoq.git
cd projeto-gpu-eoq

# 2) Crie e ative um ambiente virtual (isola as bibliotecas deste projeto)
python -m venv .venv
#   Windows (PowerShell):  .venv\Scripts\Activate.ps1
#   Windows (CMD):         .venv\Scripts\activate.bat
#   Linux / macOS:         source .venv/bin/activate

# 3) Instale as dependências
pip install -r requirements.txt

# 4) Inicie o servidor (dentro da pasta do projeto)
uvicorn app:app --reload
```

Abra **http://127.0.0.1:8000** no navegador. A documentação interativa da API fica em **http://127.0.0.1:8000/docs**.

No primeiro uso, o banco `simulacoes_gpu.db` e o log `gpu_eoq_system.log` são criados automaticamente. (No Linux/macOS, use `python3` se `python` não existir.)

---

## 7. Como usar (interface e API) e exemplos

### Interface

1. Ajuste os parâmetros no painel da esquerda (ou mantenha os valores de exemplo) e clique em calcular.
2. A tela mostra o lote ótimo recomendado, o custo logístico mínimo, a economia contra a compra mensal e o gráfico de $C(Q)$.
3. A seção **"Como a Solução foi Escolhida"** apresenta a função objetivo, $C'(Q)$ e o ponto crítico, $C''(Q)$ e a classificação, a análise de fronteira e a escolha do inteiro.
4. As tabelas de sensibilidade e o histórico (SQLite) ficam abaixo. **Importar CSV** e **Exportar CSV** estão no topo da página.

### API (exemplo)

```bash
curl -X POST http://127.0.0.1:8000/api/otimizar \
  -H "Content-Type: application/json" \
  -d '{"cenario_nome":"Exemplo","demanda_anual":24000,"custo_unitario":2200,"custo_pedido":18500,"custo_armazenagem":45,"taxa_obsolescencia":0.25,"q_min":200,"q_max":2500}'
```

Trecho do campo `resultados` da resposta (valores do cenário base hipotético):

```json
{
  "q_critico_irrestrito": 1221.65,
  "q_otimo_recomendado": 1221.65,
  "q_otimo_inteiro": 1222,
  "segunda_derivada_valor": 0.487045,
  "status_fronteira": "Ponto Interior (Ótimo Global Irrestrito dentro da capacidade)",
  "custo_total_otimo": 53526883.76,
  "custo_logistico_otimo": 726883.76,
  "pedidos_por_ano": 19.65,
  "intervalo_dias": 18.6,
  "comparacao_pedido_mensal": {
    "q_mensal": 2000.0,
    "economia_anual_estimada": 90116.24,
    "economia_percentual_logistica": 11.03
  }
}
```

| Método | Rota | O que faz |
|---|---|---|
| GET | `/` | serve a interface |
| POST | `/api/otimizar` | valida, calcula (SymPy), salva no SQLite e devolve a análise |
| GET | `/api/historico?limit=20` | últimas simulações salvas (1 a 100) |
| DELETE | `/api/historico/{id}` | remove uma simulação |
| GET | `/api/exportar-csv` | baixa o histórico em CSV |
| POST | `/api/importar-csv` | importa cenários de um CSV (corpo = texto do arquivo) |

**Erros:** dados inválidos retornam HTTP 422 (validação de campos) ou 400 (regra do modelo, importação recusada), sempre com mensagem explicando o problema. Falhas inesperadas retornam 500 com mensagem genérica e o detalhe vai para o log.

---

## 8. Estrutura do projeto e do banco de dados

```text
projeto-gpu-eoq/
├── app.py                    # API REST (FastAPI): validação, rotas, SQLite, import/export
├── modelo_eoq.py             # Motor matemático (SymPy): derivadas, ótimo, inteiro, sensibilidade
├── importacao.py             # Leitura e conversão do CSV de cenários
├── index.html                # Front-end SPA (React + Tailwind CSS + Chart.js + MathJax, via CDN)
├── experimento_sympy.py      # Script isolado para reproduzir a álgebra no terminal
├── validacao_referencia.py   # Valida o motor contra 4 métodos independentes
├── requirements.txt          # Dependências de execução
├── requirements-dev.txt      # + dependências de teste
├── exemplos/
│   └── cenarios_exemplo.csv  # 6 cenários HIPOTÉTICOS (interior e fronteiras)
├── docs/
│   └── resultados_validacao.md  # saída gerada por validacao_referencia.py --salvar
├── tests/                    # testes automatizados (pytest)
├── LICENSE                   # MIT
├── simulacoes_gpu.db         # (gerado) banco SQLite — não versionado
└── gpu_eoq_system.log        # (gerado) log de auditoria e erros — não versionado
```

Banco: `simulacoes_gpu.db` (SQLite), tabela **`simulacoes`** (uma linha por cálculo):

| Coluna | Tipo | Conteúdo |
|---|---|---|
| `id` | INTEGER (PK, autoincremento) | identificador |
| `data_hora` | TEXT | `AAAA-MM-DD HH:MM:SS` |
| `cenario_nome` | TEXT | nome do cenário |
| `demanda_anual` | REAL | $D$ |
| `custo_unitario` | REAL | $P$ |
| `custo_pedido` | REAL | $S$ |
| `custo_armazenagem` | REAL | $h$ |
| `taxa_obsolescencia` | REAL | $\theta$ como fração (0,25 = 25%) |
| `q_min`, `q_max` | REAL | limites do domínio |
| `q_critico_irrestrito` | REAL | solução de $C'(Q)=0$, ignorando o domínio |
| `q_otimo_recomendado` | REAL | ótimo contínuo já limitado ao domínio ($Q^*$) |
| `custo_total_otimo` | REAL | $C(Q^*)$, incluindo a aquisição |
| `custo_logistico_otimo` | REAL | $C(Q^*) - D \cdot P$ |
| `pedidos_por_ano` | REAL | $D / Q^*$ |
| `status_fronteira` | TEXT | ponto interior, fronteira inferior ou superior |

Para guardar o banco em outra pasta, defina a variável de ambiente `GPU_EOQ_DATA_DIR` antes de iniciar o servidor. Para um backup, basta copiar o arquivo `simulacoes_gpu.db` (ou exportar o CSV).

---

## 9. Reproduzindo os experimentos com SymPy

**Script isolado** (não precisa do servidor):

```bash
python experimento_sympy.py
```

Ele define os símbolos, monta $C(Q)$, deriva duas vezes, resolve $C'(Q)=0$ e instancia o cenário base. Saída final esperada:

```text
Resultado Numérico (Cenário Base):
-> Lote Ótimo Q* = 1221.65 kits
-> Custo Total Anual Mínimo C(Q*) = R$ 53,526,883.76
-> Valor de C''(Q*) = 0.487045 (> 0, confirma Mínimo Global)
```

**Passo a passo no terminal Python** (o mesmo que o motor faz):

```python
import sympy as sp
Q, D, P, S, h, theta = sp.symbols("Q D P S h theta", positive=True, real=True)
C = D*P + (D/Q)*S + (Q/2)*(h + theta*P)
dC = sp.diff(C, Q)                      # primeira derivada
d2C = sp.diff(dC, Q)                    # segunda derivada
q_critico = sp.solve(sp.Eq(dC, 0), Q)[0]
print(q_critico)                        # sqrt(2)*sqrt(D)*sqrt(S)/sqrt(P*theta + h)
valores = {D: 24000, P: 2200, S: 18500, h: 45, theta: 0.25}
print(float(q_critico.subs(valores)))   # 1221.65...
```

O motor usado pela API está em `modelo_eoq.py`, com as mesmas expressões.

---

## 10. Importar e exportar dados

**Exportar:** botão **Exportar CSV** na interface, ou `GET /api/exportar-csv`. O arquivo (`historico_otimizacao_gpu.csv`) usa `;` como separador, UTF-8 com BOM (abre com acentos no Excel) e traz todas as colunas da tabela `simulacoes`.

**Importar:** botão **Importar CSV** na interface, ou:

```bash
curl -X POST http://127.0.0.1:8000/api/importar-csv \
  -H "Content-Type: text/csv; charset=utf-8" \
  --data-binary @exemplos/cenarios_exemplo.csv
```

Formato (cabeçalho obrigatório, uma linha por cenário):

```text
cenario_nome;demanda_anual;custo_unitario;custo_pedido;custo_armazenagem;taxa_obsolescencia;q_min;q_max
Base RTX-5080 (hipotético);24000;2200;18500;45;0.25;200;2500
```

Regras:

- **Obrigatórias:** `demanda_anual`, `custo_unitario`, `custo_pedido`, `custo_armazenagem`, `taxa_obsolescencia`. **Opcionais:** `cenario_nome`, `q_min`, `q_max` (se vazias, valem os padrões do sistema). Colunas extras são ignoradas, então **o CSV exportado pode ser reimportado**.
- Separador `;` ou `,`. Decimal com ponto (`2200.50`) ou vírgula (`2200,50`). O ponto de milhar só é aceito junto de vírgula decimal (`1.234,56`); valores como `24.000` são **recusados por serem ambíguos**: escreva `24000`.
- A importação **recalcula** cada linha com o motor SymPy e cria **novos** registros no histórico (não atualiza os existentes).
- Linhas inválidas não impedem as demais: o sistema informa quais linhas foram ignoradas e por quê.
- Limites: arquivo em UTF-8, até 1 MB e 500 linhas.

---

## 11. Testes e validação

```bash
pip install -r requirements-dev.txt
pytest
```

O que os testes cobrem:

- **`tests/test_modelo.py`:** ponto crítico contra a fórmula de Harris, $C'(Q^*) = 0$, $C''(Q^*) > 0$, a identidade "custo de pedido = custo de armazenagem no ótimo", os três regimes de domínio (interior, MOQ, cofre), a escolha do inteiro contra enumeração (inclusive em 150 cenários aleatórios), sensibilidade, economia contra a compra mensal e rejeição de entradas inválidas.
- **`tests/test_importacao.py`:** leitura do CSV (separadores, decimais, BOM, linhas com erro, valores ambíguos).
- **`tests/test_api.py`:** rotas, validação (422/400/404), histórico e a ida e volta exportar → importar. Usa um banco temporário e é pulado se o FastAPI/httpx não estiverem instalados.

**Validação contra referências independentes:**

```bash
python validacao_referencia.py --salvar
```

Para cada cenário de `exemplos/cenarios_exemplo.csv` (hipotéticos), o $Q^*$ obtido por derivadas é comparado com: fórmula fechada de Harris, busca em grade (400.001 pontos), seção áurea e enumeração de todos os inteiros do domínio.

| Cenário | Regime | Q crítico | Q* SymPy | Fórmula | Grade | Áurea | Inteiro SymPy / ref. | Conferência |
|---|---|---:|---:|---:|---:|---:|---:|:---:|
| Base RTX-5080 (hipotético) | interior | 1221.65 | 1221.65 | 1221.65 | 1221.65 | 1221.65 | 1222 / 1222 | OK |
| Pedido de baixo custo (hipotético) | interior | 635.11 | 635.11 | 635.11 | 635.11 | 635.11 | 635 / 635 | OK |
| Obsolescência alta (hipotético) | interior | 806.57 | 806.57 | 806.57 | 806.57 | 806.57 | 807 / 807 | OK |
| Demanda baixa (hipotético) | interior | 431.92 | 431.92 | 431.92 | 431.92 | 431.92 | 432 / 432 | OK |
| MOQ ativo - fronteira inferior (hipotético) | fronteira inferior (MOQ) | 1221.65 | 2000.00 | 2000.00 | 2000.00 | 2000.00 | 2000 / 2000 | OK |
| Cofre ativo - fronteira superior (hipotético) | fronteira superior (cofre) | 1221.65 | 800.00 | 800.00 | 800.00 | 800.00 | 800 / 800 | OK |

Detalhes em [`docs/resultados_validacao.md`](docs/resultados_validacao.md). Como os dados são hipotéticos, esta validação mostra que **o método está correto e o código o implementa corretamente**; ela não mostra que os parâmetros representam uma empresa real.

---

## 12. Limitações e trabalhos futuros

**Limitações**

- Demanda determinística, sem prazo de entrega nem estoque de segurança, enquanto o artigo de 2024 trata justamente de cadeias de suprimentos **incertas**.
- Um único produto, sem desconto por quantidade e sem falta de estoque.
- $\theta$ é uma taxa única que mistura obsolescência e custo de capital; a obsolescência real não é necessariamente proporcional ao estoque médio.
- Dados hipotéticos (seção 4); a validação com dados reais de uma empresa fica como trabalho futuro.
- A interface depende de CDNs (precisa de internet).

**Trabalhos futuros**

- Calibrar $S$, $h$ e $\theta$ com dados reais (tarifas de frete e desembaraço, custo de capital, histórico de desvalorização de modelos antigos).
- Demanda estocástica com estoque de segurança e ponto de reposição.
- Descontos por quantidade e múltiplos produtos com restrição conjunta de cofre.
- Empacotar o front-end localmente para funcionar sem internet.

---

## 13. Licença

Distribuído sob a licença **MIT**. Veja o arquivo [`LICENSE`](LICENSE).

## 14. Referências

- ALNAHHAL, M.; AYLAK, B. L.; AL HAZZA, M.; SAKHRIEH, A. Economic Order Quantity: A State-of-the-Art in the Era of Uncertain Supply Chains. **Sustainability**, v. 16, n. 14, art. 5965, 2024. DOI: 10.3390/su16145965.
- HARRIS, F. W. How Many Parts to Make at Once. **Factory, The Magazine of Management**, v. 10, n. 2, p. 135–136, 1913.
