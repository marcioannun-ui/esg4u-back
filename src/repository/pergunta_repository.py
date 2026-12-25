from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.db import database as db
from src.db.models import perguntas

_p = perguntas.c


class PerguntaRepository:

    async def _listar(self, *condicoes):
        return await db.buscar(select(perguntas).where(*condicoes).order_by(_p.indice, _p.id))

    async def criar(self, payload: dict):
        return await db.inserir(perguntas, payload)

    async def buscar_por_indice(self, indice: int):
        return await self._listar(_p.indice == indice)

    async def listar_todas(self):
        return await self._listar()

    async def buscar_por_id(self, pergunta_id: int):
        return await self._listar(_p.id == pergunta_id)

    async def atualizar(self, pergunta_id: int, payload: dict):
        return await db.atualizar(perguntas, pergunta_id, payload)

    async def atualizar_indice(self, pergunta_id: int, novo_indice: int):
        """Atualiza apenas o índice de um registro específico."""
        return await db.atualizar(perguntas, pergunta_id, {"indice": novo_indice})

    async def listar_ativas(self):
        """Retorna apenas as perguntas com ativa=true, ordenadas por índice."""
        return await self._listar(_p.ativa.is_(True))

    async def listar_ativas_com_indice_gte(self, indice: int):
        return await self._listar(_p.ativa.is_(True), _p.indice >= indice)

    async def deletar(self, pergunta_id: int):
        try:
            return await db.apagar(perguntas, pergunta_id)
        except IntegrityError:
            return db.resposta({"erro": "Pergunta com respostas"}, status=409)

    async def listar_com_indice_maior_que(self, indice: int):
        """Busca todos os registros com índice maior que o informado para reordenação."""
        return await self._listar(_p.indice > indice)


pergunta_repository = PerguntaRepository()
