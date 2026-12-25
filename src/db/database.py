"""Conexão com o MySQL e respostas no mesmo formato que os serviços já consomem."""
import asyncio
from datetime import date, datetime, timezone

import httpx
from sqlalchemy import create_engine, func, select

from src.core.config import settings

engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, pool_recycle=1800)


async def executar(funcao):
    """Roda uma função de banco em uma transação, sem travar o servidor."""
    def _rodar():
        with engine.begin() as conexao:
            return funcao(conexao)

    return await asyncio.to_thread(_rodar)


def _valor(v):
    if isinstance(v, datetime):
        return v.replace(tzinfo=timezone.utc).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


def linhas(resultado) -> list[dict]:
    return [{k: _valor(v) for k, v in linha._mapping.items()} for linha in resultado]


def resposta(dados, status: int = 200, total: int | None = None) -> httpx.Response:
    headers = {}
    if total is not None:
        headers["Content-Range"] = f"0-{max(len(dados) - 1, 0)}/{total}"
    # O "request" fictício permite usar raise_for_status() como antes
    return httpx.Response(status, json=dados, headers=headers,
                          request=httpx.Request("GET", "mysql://local"))


def agora() -> datetime:
    """Data e hora em UTC, sem fuso, como gravadas no banco."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def para_utc(texto: str) -> datetime:
    dt = datetime.fromisoformat(texto)
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def contem(coluna, texto: str):
    """Busca parcial sem diferenciar maiúsculas, tratando % e _ como texto."""
    return coluna.contains(texto, autoescape=True)


async def buscar(consulta) -> httpx.Response:
    return await executar(lambda c: resposta(linhas(c.execute(consulta))))


async def buscar_paginado(consulta, pagina: int, por_pagina: int) -> httpx.Response:
    def _f(c):
        total = c.execute(
            select(func.count()).select_from(consulta.order_by(None).subquery())
        ).scalar_one()
        dados = linhas(c.execute(consulta.limit(por_pagina).offset((pagina - 1) * por_pagina)))
        return resposta(dados, total=total)

    return await executar(_f)


async def inserir(tabela, registro: dict) -> httpx.Response:
    def _f(c):
        novo = c.execute(tabela.insert().values(**registro))
        chave = registro.get("id") or novo.inserted_primary_key[0]
        return resposta(linhas(c.execute(select(tabela).where(tabela.c.id == chave))), status=201)

    return await executar(_f)


async def atualizar(tabela, id_registro, dados: dict) -> httpx.Response:
    def _f(c):
        c.execute(tabela.update().where(tabela.c.id == id_registro).values(**dados))
        return resposta(linhas(c.execute(select(tabela).where(tabela.c.id == id_registro))))

    return await executar(_f)


async def apagar(tabela, id_registro) -> httpx.Response:
    def _f(c):
        c.execute(tabela.delete().where(tabela.c.id == id_registro))
        return resposta([])

    return await executar(_f)
