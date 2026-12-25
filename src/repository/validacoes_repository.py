from sqlalchemy import select

from src.db import database as db
from src.db.models import validacoes

_v = validacoes.c


class ValidacoesRepository:

    async def criar_validacao(self, payload: dict):
        return await db.inserir(validacoes, payload)

    async def buscar_por_id(self, validacao_id: int):
        return await db.buscar(select(validacoes).where(_v.id == validacao_id))

    async def atualizar_validacao(self, validacao_id: int, payload: dict):
        return await db.atualizar(validacoes, validacao_id, payload)

    async def listar_por_avaliador_email(self, avaliador_email: str):
        return await db.buscar(select(validacoes).where(_v.avaliador == avaliador_email))

    async def listar_por_pedido_por_email(self, pedido_por_email: str):
        return await db.buscar(select(validacoes).where(_v.pedido_por == pedido_por_email))

    async def listar_validacoes_por_email_e_resposta(self, pedido_por_email: str, id_resposta: int):
        return await db.buscar(
            select(_v.id).where(_v.pedido_por == pedido_por_email, _v.id_resposta == id_resposta)
        )

    async def listar_resolvidas_por_respostas(self, pedido_por_email: str, ids_respostas: list[int]):
        """Validações já respondidas (validado ou rejeitado) das respostas informadas."""
        return await db.buscar(
            select(validacoes).where(
                _v.pedido_por == pedido_por_email,
                _v.id_resposta.in_(ids_respostas),
                _v.validado != "pendente",
            )
        )

    async def listar_todas_paginado(
        self,
        page: int,
        per_page: int,
        filtro_pedido_por: str | None = None,
        filtro_avaliador: str | None = None,
    ):
        consulta = select(validacoes).order_by(_v.created_at.desc(), _v.id.desc())
        if filtro_avaliador:
            consulta = consulta.where(db.contem(_v.avaliador, filtro_avaliador))
        return await db.buscar_paginado(consulta, page, per_page)

    async def listar_todas_para_exportacao(self):
        return await db.buscar(select(validacoes).order_by(_v.created_at.desc(), _v.id.desc()))


validacoes_repository = ValidacoesRepository()
