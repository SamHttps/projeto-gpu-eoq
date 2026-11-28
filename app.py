"""
app.py - API REST (FastAPI) do otimizador de lote econômico (EOQ) da Amazonas GPU Tech.

Responsabilidades deste arquivo:
  * receber e validar os dados (Pydantic);
  * chamar o motor matemático (modelo_eoq.py, que usa SymPy);
  * gravar/ler o histórico no SQLite;
  * importar/exportar cenários em CSV;
  * servir o front-end (index.html).
"""
import csv
import io
import logging
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator

from importacao import ler_csv_cenarios, valor_ambiguo
from modelo_eoq import resolver_modelo

# ==========================================
# CAMINHOS (não dependem da pasta onde você roda o comando)
# ==========================================
BASE_DIR = Path(__file__).resolve().parent
# Banco e log ficam em DATA_DIR. Por padrão, a própria pasta do projeto;
# a variável de ambiente GPU_EOQ_DATA_DIR permite mudar (usada nos testes).
DATA_DIR = Path(os.environ.get("GPU_EOQ_DATA_DIR", BASE_DIR))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "simulacoes_gpu.db"
LOG_PATH = DATA_DIR / "gpu_eoq_system.log"
MAX_BYTES_IMPORTACAO = 1_000_000  # 1 MB

# ==========================================
# CONFIGURAÇÃO DE LOGS E APLICAÇÃO
# ==========================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("AmazonasGPUSupplyChain")

app = FastAPI(
    title="API de Otimização Logística - Amazonas GPU Tech",
    description="Sistema de Apoio à Decisão baseado em Cálculo Diferencial (EOQ com Obsolescência) usando SymPy.",
    version="1.1.0",
)

# O front é servido pela própria API (mesma origem), então o CORS aberto só
# facilita testes com outras ferramentas. Sem credenciais.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# PERSISTÊNCIA EM BANCO DE DADOS (SQLITE)
# ==========================================
def _conectar():
    """Abre uma conexão e garante que ela seja fechada ao sair do 'with'."""
    return closing(sqlite3.connect(DB_PATH))


def init_db():
    try:
        with _conectar() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS simulacoes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    data_hora TEXT NOT NULL,
                    cenario_nome TEXT NOT NULL,
                    demanda_anual REAL NOT NULL,
                    custo_unitario REAL NOT NULL,
                    custo_pedido REAL NOT NULL,
                    custo_armazenagem REAL NOT NULL,
                    taxa_obsolescencia REAL NOT NULL,
                    q_min REAL NOT NULL,
                    q_max REAL NOT NULL,
                    q_critico_irrestrito REAL NOT NULL,
                    q_otimo_recomendado REAL NOT NULL,
                    custo_total_otimo REAL NOT NULL,
                    custo_logistico_otimo REAL NOT NULL,
                    pedidos_por_ano REAL NOT NULL,
                    status_fronteira TEXT NOT NULL
                )
            """)
            conn.commit()
        logger.info("Banco de dados SQLite inicializado com sucesso.")
    except Exception as e:
        logger.error(f"Erro ao inicializar banco de dados: {e}")


init_db()


def salvar_simulacao(dados, analise):
    """Grava uma simulação no SQLite e devolve (id, data_hora)."""
    res = analise["resultados"]
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _conectar() as conn:
        cursor = conn.execute("""
            INSERT INTO simulacoes (
                data_hora, cenario_nome, demanda_anual, custo_unitario, custo_pedido,
                custo_armazenagem, taxa_obsolescencia, q_min, q_max,
                q_critico_irrestrito, q_otimo_recomendado, custo_total_otimo,
                custo_logistico_otimo, pedidos_por_ano, status_fronteira
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            agora, dados.cenario_nome, dados.demanda_anual, dados.custo_unitario,
            dados.custo_pedido, dados.custo_armazenagem, dados.taxa_obsolescencia,
            dados.q_min, dados.q_max, res["q_critico_irrestrito"],
            res["q_otimo_recomendado"], res["custo_total_otimo"],
            res["custo_logistico_otimo"], res["pedidos_por_ano"], res["status_fronteira"],
        ))
        conn.commit()
        return cursor.lastrowid, agora


# ==========================================
# MODELOS DE ENTRADA E VALIDAÇÃO (PYDANTIC)
# ==========================================
class SimulacaoInput(BaseModel):
    cenario_nome: str = Field(default="Lote Kits RTX-5080 (GPU + GDDR7)", min_length=3, max_length=100)
    demanda_anual: float = Field(..., gt=0)
    custo_unitario: float = Field(..., gt=0)
    custo_pedido: float = Field(..., gt=0)
    custo_armazenagem: float = Field(..., ge=0)
    taxa_obsolescencia: float = Field(..., ge=0, le=5.0)
    q_min: float = Field(default=50.0, gt=0)
    q_max: float = Field(default=5000.0, gt=0)

    @model_validator(mode="after")
    def validar_dominio(self):
        if self.q_min >= self.q_max:
            raise ValueError("O limite inferior (Q_min) deve ser estritamente menor que o limite superior (Q_max).")
        if (self.custo_armazenagem + self.taxa_obsolescencia * self.custo_unitario) <= 0:
            raise ValueError("O custo total de manutenção de estoque (h + theta*P) deve ser maior que zero.")
        return self


def resolver_modelo_sympy(dados: SimulacaoInput):
    """Ponte entre a API e o motor matemático (modelo_eoq.py)."""
    return resolver_modelo(
        demanda_anual=dados.demanda_anual,
        custo_unitario=dados.custo_unitario,
        custo_pedido=dados.custo_pedido,
        custo_armazenagem=dados.custo_armazenagem,
        taxa_obsolescencia=dados.taxa_obsolescencia,
        q_min=dados.q_min,
        q_max=dados.q_max,
    )


def _mensagem_erro(exc: ValueError) -> str:
    """Transforma um erro do Pydantic (ou ValueError comum) em texto curto e legível."""
    erros = getattr(exc, "errors", None)
    if callable(erros):
        partes = []
        for e in erros():
            campo = ".".join(str(x) for x in e.get("loc", ()))
            msg = str(e.get("msg", "")).removeprefix("Value error, ")
            partes.append(f"{campo}: {msg}" if campo else msg)
        return "; ".join(partes)
    return str(exc)


# ==========================================
# ENDPOINTS DA API REST
# ==========================================
@app.get("/")
def servir_frontend():
    return FileResponse(BASE_DIR / "index.html")


@app.post("/api/otimizar")
def otimizar_estoque(dados: SimulacaoInput):
    try:
        logger.info(f"Iniciando otimização para cenário: {dados.cenario_nome}")
        analise = resolver_modelo_sympy(dados)
        sim_id, agora = salvar_simulacao(dados, analise)
        logger.info(f"Simulação ID={sim_id} concluída. Q*={analise['resultados']['q_otimo_recomendado']}")
        return {"id": sim_id, "data_hora": agora, "entrada": dados.model_dump(), **analise}

    except ValueError as ve:
        logger.warning(f"Erro de validação: {ve}")
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Erro interno na otimização: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Erro interno ao processar modelagem simbólica.")


@app.get("/api/historico")
def listar_historico(limit: int = Query(default=20, ge=1, le=100)):
    try:
        with _conectar() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM simulacoes ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(row) for row in rows]
    except Exception as e:
        logger.error(f"Erro ao buscar histórico: {e}")
        raise HTTPException(status_code=500, detail="Erro ao acessar banco de dados.")


@app.delete("/api/historico/{sim_id}")
def deletar_simulacao(sim_id: int):
    try:
        with _conectar() as conn:
            cursor = conn.execute("DELETE FROM simulacoes WHERE id = ?", (sim_id,))
            conn.commit()
            apagou = cursor.rowcount > 0
    except Exception as e:
        logger.error(f"Erro ao deletar simulação: {e}")
        raise HTTPException(status_code=500, detail="Erro ao deletar registro.")
    if not apagou:
        raise HTTPException(status_code=404, detail="Simulação não encontrada.")
    logger.info(f"Simulação ID={sim_id} removida.")
    return {"mensagem": "Simulação removida com sucesso."}


def _formatar_numero(valor):
    """Números do CSV exportado: um valor como 45.125 vira 45.1250, para que a
    importação não o confunda com um milhar (ver importacao.valor_ambiguo)."""
    if isinstance(valor, float):
        texto = repr(valor)
        return texto + "0" if valor_ambiguo(texto) else texto
    return valor


@app.get("/api/exportar-csv")
def exportar_csv():
    try:
        with _conectar() as conn:
            cursor = conn.execute("SELECT * FROM simulacoes ORDER BY id DESC")
            rows = cursor.fetchall()
            headers = [d[0] for d in cursor.description]

        saida = io.StringIO()
        writer = csv.writer(saida, delimiter=";")
        writer.writerow(headers)
        writer.writerows([_formatar_numero(c) for c in linha] for linha in rows)

        # O BOM (\ufeff) faz o Excel abrir os acentos corretamente.
        conteudo = "\ufeff" + saida.getvalue()
        return StreamingResponse(
            iter([conteudo]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=historico_otimizacao_gpu.csv"},
        )
    except Exception as e:
        logger.error(f"Erro ao exportar CSV: {e}")
        raise HTTPException(status_code=500, detail="Erro ao gerar arquivo CSV.")


@app.post("/api/importar-csv")
async def importar_csv(request: Request):
    """
    Importa cenários de um CSV (corpo da requisição em texto). Cada linha válida é
    recalculada pelo motor SymPy e salva no histórico. Linhas inválidas não impedem
    as demais: voltam listadas em "erros".
    """
    corpo = await request.body()
    if len(corpo) > MAX_BYTES_IMPORTACAO:
        raise HTTPException(status_code=413, detail="Arquivo maior que 1 MB.")
    try:
        texto = corpo.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="O arquivo deve estar codificado em UTF-8.")

    try:
        linhas, erros = ler_csv_cenarios(texto)
    except ValueError as ve:
        logger.warning(f"Importação recusada: {ve}")
        raise HTTPException(status_code=400, detail=str(ve))

    ids = []
    for numero, campos in linhas:
        try:
            dados = SimulacaoInput(**campos)
            analise = resolver_modelo_sympy(dados)
            sim_id, _ = salvar_simulacao(dados, analise)
            ids.append(sim_id)
        except ValueError as ve:  # inclui ValidationError do Pydantic
            erros.append({"linha": numero, "erro": _mensagem_erro(ve)})
        except Exception as e:
            logger.error(f"Erro ao importar linha {numero}: {e}", exc_info=True)
            erros.append({"linha": numero, "erro": "erro interno ao processar a linha"})

    erros.sort(key=lambda e: e["linha"])
    if not ids:
        resumo = "; ".join(f"linha {e['linha']}: {e['erro']}" for e in erros[:3]) or "nenhuma linha de dados"
        raise HTTPException(status_code=400, detail=f"Nenhuma linha válida para importar ({resumo}).")

    logger.info(f"Importação concluída: {len(ids)} cenário(s) importado(s), {len(erros)} com erro.")
    return {"importadas": len(ids), "com_erro": len(erros), "ids": ids, "erros": erros}
