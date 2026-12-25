from sqlalchemy import func, select

from src.db import database as db
from src.db.models import bugs, convites, evidencias, usuarios, validacoes


def _contar(c, tabela, *condicoes) -> int:
    return c.execute(select(func.count()).select_from(tabela).where(*condicoes)).scalar_one()


def _ranking():
    u = usuarios.c
    posicao = func.row_number().over(order_by=(u.score_esg.desc(), u.nome, u.id))
    return select(posicao.label("posicao"), u.id, u.nome, u.foto_perfil, u.score_esg).subquery()


class DashboardRepository:

    async def get_dashboard_data(self):
        def _f(c):
            media = c.execute(select(func.avg(usuarios.c.score_esg))).scalar()
            enviados = _contar(c, convites)
            convertidos = _contar(c, convites, convites.c.status == "Convertido")
            return db.resposta([{
                "total_usuarios": _contar(c, usuarios),
                "score_esg_medio": round(float(media or 0), 2),
                "evidencias_anexadas": _contar(c, evidencias),
                "validacoes_pendentes": _contar(c, validacoes, validacoes.c.validado == "pendente"),
                "convites_enviados": enviados,
                "taxa_conversao_convites": round(100 * convertidos / enviados, 2) if enviados else 0,
                "bugs_reportados": _contar(c, bugs),
            }])

        return await db.executar(_f)

    async def get_top_10(self):
        r = _ranking()
        return await db.buscar(select(r).order_by(r.c.posicao).limit(10))

    async def get_user_position(self, user_id: str):
        r = _ranking()
        return await db.buscar(select(r).where(r.c.id == user_id))


dashboard_repository = DashboardRepository()
