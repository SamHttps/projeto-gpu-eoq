"""Configuração comum dos testes: põe a raiz do projeto no sys.path e isola o banco/log de teste."""
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

# Banco e log de teste ficam numa pasta temporária (nunca no seu simulacoes_gpu.db real).
os.environ["GPU_EOQ_DATA_DIR"] = tempfile.mkdtemp(prefix="gpu_eoq_teste_")
