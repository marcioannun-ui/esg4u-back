from src.repository.evidencias_repository import evidencias_repository
from src.repository.respostas_repository import resposta_repository
from src.repository.user_repository import user_repository
from src.repository.validacoes_repository import validacoes_repository


def pontuacao_da_resposta(resposta: dict, evidencia: dict | None, validacao: dict | None) -> float:
    """Pontuação de uma resposta conforme evidência e validação por par."""
    base = resposta["pontuacao"]
    pontos_evidencia = evidencia["pontuacao"] if evidencia else None

    if validacao and validacao["validado"] == "rejeitado":
        return base

    if validacao and validacao["validado"] == "validado":
        # O teto impede manter a nota antiga se a resposta for reduzida depois
        teto = base * (1.7 if evidencia else 1.2)
        validada = min(validacao["pontuacao"], teto)
        return max(validada, pontos_evidencia or 0)

    return pontos_evidencia if evidencia else base


async def recalcular_score(usuario_id: str, email: str) -> None:
    """Único cálculo do score ESG, usado por questionário, evidências e validações."""
    res_respostas = await resposta_repository.listar_por_usuario(usuario_id)
    # Se a consulta falhar, mantém o score atual em vez de zerá-lo
    res_respostas.raise_for_status()
    respostas = res_respostas.json()

    evidencias, validacoes = {}, {}
    if respostas:
        ids = [r["id"] for r in respostas]
        res_evid = await evidencias_repository.listar_por_respostas(ids)
        if res_evid.status_code == 200:
            evidencias = {e["id_resposta"]: e for e in res_evid.json()}
        res_val = await validacoes_repository.listar_resolvidas_por_respostas(email, ids)
        res_val.raise_for_status()
        validacoes = {v["id_resposta"]: v for v in res_val.json()}

    total = sum(
        pontuacao_da_resposta(r, evidencias.get(r["id"]), validacoes.get(r["id"]))
        for r in respostas
    )
    await user_repository.atualizar_score_esg(usuario_id, round(total, 2))
