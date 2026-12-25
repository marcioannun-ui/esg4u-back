import os
from dotenv import load_dotenv

load_dotenv()


def _url_banco() -> str:
    url = os.getenv("DATABASE_URL") or os.getenv("MYSQL_URL") or ""
    # A Railway entrega "mysql://..."; o driver usado aqui é o PyMySQL
    if url.startswith("mysql://"):
        url = "mysql+pymysql://" + url[len("mysql://"):]
    return url


def _url_publica() -> str:
    url = os.getenv("PUBLIC_BASE_URL", "")
    if not url and os.getenv("RAILWAY_PUBLIC_DOMAIN"):
        url = f"https://{os.getenv('RAILWAY_PUBLIC_DOMAIN')}"
    return (url or "http://localhost:8000").rstrip("/")


class Settings:
    DATABASE_URL = _url_banco()
    JWT_SECRET = os.getenv("JWT_SECRET", "")
    JWT_EXPIRA_MINUTOS = int(os.getenv("JWT_EXPIRA_MINUTOS", "60"))
    UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")
    PUBLIC_BASE_URL = _url_publica()
    FRONTEND_URL = os.getenv("FRONTEND_URL", "https://www.esg4u.com.br").rstrip("/")
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()


settings = Settings()

if not settings.DATABASE_URL:
    raise RuntimeError("Defina DATABASE_URL (ou MYSQL_URL) com o endereço do banco MySQL.")
if len(settings.JWT_SECRET) < 32:
    raise RuntimeError("Defina JWT_SECRET com pelo menos 32 caracteres aleatórios.")
