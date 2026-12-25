from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.exc import IntegrityError

from src.db import database as db
from src.db.models import respostas_perguntas

_r = respostas_perguntas.c


class RespostaRepository:

    async def upsert_lote(self, registros: list):
        """
        Insere ou atualiza múltiplas respostas, usando a UNIQUE
        (respondido_por, id_pergunta) como chave de conflito.
        """
        def _f(c):
            for registro in registros:
                comando = insert(respostas_perguntas).values(**registro)
                c.execute(comando.on_duplicate_key_update(pontuacao=registro["pontuacao"]))
            return db.resposta([])

        try:
            return await db.executar(_f)
        except IntegrityError:
            return db.resposta({"erro": "Pergunta inexistente"}, status=409)

    async def listar_por_usuario(self, usuario_id: str):
        return await db.buscar(
            select(_r.id, _r.id_pergunta, _r.pontuacao).where(_r.respondido_por == usuario_id)
        )

    async def listar_por_usuario_e_pergunta(self, usuario_id: str, id_pergunta: int):
        return await db.buscar(
            select(_r.id, _r.pontuacao)
            .where(_r.respondido_por == usuario_id, _r.id_pergunta == id_pergunta)
        )

    async def buscar_por_id(self, resposta_id: int):
        return await db.buscar(
            select(_r.id, _r.id_pergunta, _r.pontuacao, _r.respondido_por)
            .where(_r.id == resposta_id)
        )


resposta_repository = RespostaRepository()
