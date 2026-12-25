from datetime import datetime

from sqlalchemy import select

from src.core import storage
from src.db import database as db
from src.db.models import bugs


class BugsRepository:

    async def criar(self, payload: dict):
        return await db.inserir(bugs, payload)

    async def atualizar_status(self, bug_id: int, status: str):
        return await db.atualizar(bugs, bug_id, {"status": status})

    async def listar_paginado(
        self,
        page: int,
        per_page: int,
        filtro_status: str | None = None,
        dt_inicio: str | None = None,
        dt_fim: str | None = None,
    ):
        consulta = select(bugs).order_by(bugs.c.created_at.desc())
        try:
            if filtro_status:
                consulta = consulta.where(bugs.c.status == filtro_status)
            if dt_inicio:
                consulta = consulta.where(bugs.c.created_at >= datetime.fromisoformat(dt_inicio))
            if dt_fim:
                fim = datetime.fromisoformat(f"{dt_fim}T23:59:59")
                consulta = consulta.where(bugs.c.created_at <= fim)
        except ValueError:
            return db.resposta({"erro": "Data inválida"}, status=400)
        return await db.buscar_paginado(consulta, page, per_page)

    async def upload_print(self, file_bytes: bytes, content_type: str) -> str:
        return storage.salvar("prints", file_bytes, content_type)

    async def listar_todos_para_exportacao(self):
        return await db.buscar(select(bugs).order_by(bugs.c.created_at.desc()))


bugs_repository = BugsRepository()
