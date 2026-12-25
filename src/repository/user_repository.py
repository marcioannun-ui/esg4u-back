from sqlalchemy import select

from src.core import storage
from src.db import database as db
from src.db.models import auth_tokens, credenciais, parametros, usuarios

# Colunas que podem ser usadas como filtro na listagem
FILTROS = ("nome", "email", "estado", "cidade")


def _filtrar(consulta, filtros: dict | None):
    for chave, valor in (filtros or {}).items():
        if chave in FILTROS:
            consulta = consulta.where(db.contem(usuarios.c[chave], valor))
    return consulta


class UserRepository:
    # Usuarios

    async def create_user(self, user_data: dict):
        return await db.inserir(usuarios, user_data)

    async def find_by_email(self, email: str):
        return await db.buscar(select(usuarios).where(usuarios.c.email == email))

    async def find_by_id(self, user_id: str):
        return await db.buscar(select(usuarios).where(usuarios.c.id == user_id))

    # Credenciais

    async def create_credential(self, user_id: str, email: str, senha_hash: str):
        def _f(c):
            c.execute(credenciais.insert().values(
                user_id=user_id, email=email, senha_hash=senha_hash, email_confirmado=False,
            ))

        await db.executar(_f)

    async def find_credential_by_email(self, email: str) -> dict | None:
        dados = (await db.buscar(select(credenciais).where(credenciais.c.email == email))).json()
        return dados[0] if dados else None

    async def find_credential_by_id(self, user_id: str) -> dict | None:
        dados = (await db.buscar(select(credenciais).where(credenciais.c.user_id == user_id))).json()
        return dados[0] if dados else None

    async def update_credential(self, user_id: str, dados: dict):
        def _f(c):
            c.execute(credenciais.update().where(credenciais.c.user_id == user_id).values(**dados))

        await db.executar(_f)

    async def delete_user(self, user_id: str):
        """Apaga perfil e credenciais juntos; os demais registros caem em cascata."""
        def _f(c):
            c.execute(credenciais.delete().where(credenciais.c.user_id == user_id))
            c.execute(usuarios.delete().where(usuarios.c.id == user_id))
            return db.resposta([])

        return await db.executar(_f)

    # Template

    async def get_template_by_name(self, template_name: str):
        consulta = select(parametros.c.conteudo).where(parametros.c.id == template_name)
        return (await db.buscar(consulta)).json()

    # Código / Reset de senha

    async def create_token(self, data: dict):
        data = {**data, "expires_at": db.para_utc(data["expires_at"])}
        return await db.inserir(auth_tokens, data)

    async def _tokens(self, *condicoes):
        return await db.buscar(
            select(auth_tokens)
            .where(auth_tokens.c.usado.is_(False), *condicoes)
            .order_by(auth_tokens.c.id.desc())
        )

    async def get_token_by_valor(self, valor: str, tipo: str):
        return await self._tokens(auth_tokens.c.codigo == valor, auth_tokens.c.tipo == tipo)

    async def get_token_by_codigo(self, codigo: str):
        return await self.get_token_by_valor(codigo, "email_confirmacao")

    async def get_token_by_user(self, user_id: str, tipo: str):
        return await self._tokens(auth_tokens.c.user_id == user_id, auth_tokens.c.tipo == tipo)

    async def update_token(self, token_id: int, codigo: str, expires_at: str):
        return await db.atualizar(
            auth_tokens, token_id,
            {"codigo": codigo, "expires_at": db.para_utc(expires_at), "usado": False},
        )

    async def mark_token_used(self, token_id: int):
        return await db.atualizar(auth_tokens, token_id, {"usado": True})

    # Listagens e atualizações

    async def list_users_paginated(self, page: int, per_page: int, filters: dict | None = None):
        consulta = _filtrar(select(usuarios), filters).order_by(usuarios.c.nome)
        return await db.buscar_paginado(consulta, page, per_page)

    async def update_user(self, user_id: str, data: dict):
        return await db.atualizar(usuarios, user_id, data)

    async def list_all_users_for_export(self):
        u = usuarios.c
        return await db.buscar(
            select(u.id, u.nome, u.email, u.score_esg, u.trust_score, u.reputacao, u.admin)
            .order_by(u.nome)
        )

    async def list_all_users_excluding_one(self, exclude_user_id: str):
        u = usuarios.c
        return await db.buscar(
            select(u.id, u.nome, u.email).where(u.id != exclude_user_id).order_by(u.nome)
        )

    async def atualizar_status_questionario(self, usuario_id: str, status: str):
        return await db.atualizar(usuarios, usuario_id, {"status_questionario": status})

    async def atualizar_score_esg(self, usuario_id: str, novo_score: float):
        return await db.atualizar(usuarios, usuario_id, {"score_esg": novo_score})

    async def upload_profile_photo(self, file_bytes: bytes, content_type: str) -> str:
        return storage.salvar("foto_perfil", file_bytes, content_type)


user_repository = UserRepository()
