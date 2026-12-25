"""Senhas (bcrypt) e sessão (JWT)."""
import hashlib
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from src.core.config import settings

TAMANHO_MAXIMO_SENHA = 72  # limite do bcrypt, em bytes


def gerar_hash(senha: str) -> str:
    return bcrypt.hashpw(senha.encode(), bcrypt.gensalt()).decode()


def conferir_senha(senha: str, senha_hash: str) -> bool:
    if len(senha.encode()) > TAMANHO_MAXIMO_SENHA:
        return False
    return bcrypt.checkpw(senha.encode(), senha_hash.encode())


def versao_senha(senha_hash: str) -> str:
    """Muda junto com a senha, encerrando as sessões antigas."""
    return hashlib.sha256(senha_hash.encode()).hexdigest()[:16]


def criar_token(user_id: str, senha_hash: str) -> str:
    agora = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": user_id,
            "ver": versao_senha(senha_hash),
            "iat": agora,
            "exp": agora + timedelta(minutes=settings.JWT_EXPIRA_MINUTOS),
        },
        settings.JWT_SECRET,
        algorithm="HS256",
    )


def ler_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token, settings.JWT_SECRET, algorithms=["HS256"],
            options={"require": ["sub", "exp", "ver"]},
        )
    except jwt.PyJWTError:
        return None
