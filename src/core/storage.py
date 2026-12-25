"""Arquivos enviados pelos usuários, gravados em disco (volume na Railway)."""
import uuid
from pathlib import Path

from src.core.config import settings
from src.core.uploads import TIPOS_IMAGEM

PASTAS = ("evidencias", "foto_perfil", "prints")


def preparar_pastas() -> Path:
    raiz = Path(settings.UPLOAD_DIR)
    for pasta in PASTAS:
        (raiz / pasta).mkdir(parents=True, exist_ok=True)
    return raiz


def salvar(pasta: str, conteudo: bytes, content_type: str) -> str:
    """Grava com nome aleatório e devolve o endereço público."""
    # A extensão vem do tipo validado, nunca do nome enviado pelo usuário
    nome = f"{uuid.uuid4().hex}.{TIPOS_IMAGEM[content_type]}"
    (preparar_pastas() / pasta / nome).write_bytes(conteudo)
    return f"{settings.PUBLIC_BASE_URL}/arquivos/{pasta}/{nome}"
