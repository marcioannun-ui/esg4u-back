from sqlalchemy import select

from src.db import database as db
from src.db.models import evidencias


class EvidenciasRepository:

    async def criar(self, payload: dict):
        return await db.inserir(evidencias, payload)

    async def buscar_por_id(self, evidencia_id: int):
        return await db.buscar(select(evidencias).where(evidencias.c.id == evidencia_id))

    async def buscar_por_resposta(self, id_resposta: int):
        return await self.listar_por_respostas([id_resposta])

    async def listar_por_respostas(self, ids_respostas: list[int]):
        """Retorna evidências cujo id_resposta está na lista fornecida."""
        return await db.buscar(
            select(evidencias)
            .where(evidencias.c.id_resposta.in_(ids_respostas))
            .order_by(evidencias.c.id)
        )

    async def atualizar_pontuacao(self, evidencia_id: int, nova_pontuacao: float):
        return await db.atualizar(evidencias, evidencia_id, {"pontuacao": nova_pontuacao})

    async def listar_ids_respostas_com_evidencia(self, ids_respostas: list):
        return await self.listar_por_respostas(ids_respostas)


evidencias_repository = EvidenciasRepository()
