"""Cria as tabelas e grava os dados mínimos. Pode ser executado várias vezes."""
import csv
from pathlib import Path

from sqlalchemy import func, select

from src.db import models
from src.db.database import engine

_RODAPE = "<p>Equipe ESG4U</p>"

TEMPLATES = {
    "template_email_codigo":
        "<p>Seu código de verificação no ESG4U é <strong>{{CODIGO_DE_CONFIRMACAO}}</strong>.</p>"
        "<p>Ele vale por 24 horas.</p>" + _RODAPE,
    "template_email_reset_senha":
        "<p>Para criar uma nova senha no ESG4U, acesse o link abaixo (válido por 1 hora):</p>"
        '<p><a href="{{LINK_RESET}}">Redefinir senha</a></p>' + _RODAPE,
    "template_email_solicitacao_validacao":
        "<p>Olá, {{NOME_AVALIADOR}}.</p>"
        "<p>{{NOME_SOLICITANTE}} pediu que você valide uma resposta no ESG4U.</p>" + _RODAPE,
    "template_email_convite":
        "<p>{{NOME_REMETENTE}} convidou você para o ESG4U.</p>"
        '<p><a href="https://www.esg4u.com.br">Conhecer o ESG4U</a></p>' + _RODAPE,
}

ARQUIVO_PERGUNTAS = Path(__file__).resolve().parents[2] / "dados" / "perguntas.csv"


def inicializar():
    models.metadata.create_all(engine)
    with engine.begin() as c:
        existentes = set(c.execute(select(models.parametros.c.id)).scalars())
        for chave, conteudo in TEMPLATES.items():
            if chave not in existentes:
                c.execute(models.parametros.insert().values(id=chave, conteudo=conteudo))

        total = c.execute(select(func.count()).select_from(models.perguntas)).scalar_one()
        if total == 0 and ARQUIVO_PERGUNTAS.exists():
            importar_perguntas(c, ARQUIVO_PERGUNTAS)


def importar_perguntas(c, arquivo: Path):
    """Aceita o CSV gerado pelo botão de exportar perguntas do próprio ESG4U."""
    with arquivo.open(encoding="utf-8-sig", newline="") as f:
        for linha in csv.DictReader(f):
            c.execute(models.perguntas.insert().values(
                indice=int(linha["indice"]),
                ativa=linha["ativa"].strip().lower() in ("true", "1", "sim"),
                eixo_esg=linha["eixo_esg"],
                tema=linha["tema"],
                pergunta=linha["pergunta"],
                exemplo=linha.get("exemplo") or None,
            ))
