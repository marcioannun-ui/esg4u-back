from datetime import date

from sqlalchemy import func, select

from src.db import database as db
from src.db.models import convites, usuarios

_c = convites.c
_CAMPOS = (_c.id, _c.remetente, _c.destinatario, _c.status, _c.dt_envio)


def _filtrar(consulta, filtros: dict):
    """Filtros exatos; data inválida não retorna registros."""
    for chave, valor in filtros.items():
        if chave == "dt_envio":
            try:
                valor = date.fromisoformat(valor)
            except ValueError:
                valor = None
        if chave in ("destinatario", "status", "dt_envio"):
            consulta = consulta.where(_c[chave] == valor)
    return consulta


class ConvitesRepository:

    async def criar(self, remetente_id: str, destinatario_email: str):
        return await db.inserir(convites, {
            "remetente": remetente_id,
            "destinatario": destinatario_email,
            "status": "Pendente",
            "dt_envio": date.today(),
        })

    async def listar_por_remetente(self, remetente_id: str, page: int, per_page: int, filtros: dict):
        consulta = select(*_CAMPOS).where(_c.remetente == remetente_id)
        consulta = _filtrar(consulta, filtros).order_by(_c.dt_envio.desc(), _c.id.desc())
        return await db.buscar_paginado(consulta, page, per_page)

    async def listar_todos(self, page: int, per_page: int, filtros: dict):
        consulta = (
            select(*_CAMPOS, usuarios.c.nome.label("remetente_nome"))
            .join(usuarios, usuarios.c.id == _c.remetente)
        )
        if filtros.get("remetente"):
            consulta = consulta.where(db.contem(usuarios.c.nome, filtros["remetente"]))
        consulta = _filtrar(consulta, filtros).order_by(_c.dt_envio.desc(), _c.id.desc())

        res = await db.buscar_paginado(consulta, page, per_page)
        dados = [{**d, "remetente": {"nome": d.pop("remetente_nome")}} for d in res.json()]
        total = int(res.headers["Content-Range"].split("/")[1])
        return db.resposta(dados, total=total)

    async def contar_por_status(self, remetente_id: str, status: str):
        consulta = select(func.count()).select_from(convites).where(
            _c.remetente == remetente_id, _c.status == status
        )
        total = await db.executar(lambda c: c.execute(consulta).scalar_one())
        return db.resposta([], total=total)

    async def buscar_por_destinatario(self, destinatario_email: str):
        return await db.buscar(
            select(_c.id, _c.status).where(_c.destinatario == destinatario_email)
        )

    async def atualizar_status(self, convite_id: int, novo_status: str):
        return await db.atualizar(convites, convite_id, {"status": novo_status})

    async def listar_todos_para_exportar(self):
        return await db.buscar(
            select(*_CAMPOS, _c.created_at).order_by(_c.dt_envio.desc(), _c.id.desc())
        )


convites_repository = ConvitesRepository()
