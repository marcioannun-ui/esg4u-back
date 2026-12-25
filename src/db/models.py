"""Estrutura do banco. As tabelas são criadas automaticamente na primeira execução."""
from sqlalchemy import (
    Boolean, Column, Date, DateTime, Double, ForeignKey, Integer, MetaData,
    String, Table, Text, UniqueConstraint,
)

from src.db.database import agora

metadata = MetaData()

_opcoes = {"mysql_charset": "utf8mb4", "mysql_engine": "InnoDB"}


def _criado_em():
    return Column("created_at", DateTime, nullable=False, default=agora)


def _fk_usuario(nome, **kw):
    return Column(nome, String(36), ForeignKey("usuarios.id", ondelete="CASCADE"), **kw)


usuarios = Table(
    "usuarios", metadata,
    Column("id", String(36), primary_key=True),
    Column("nome", String(200), nullable=False),
    Column("email", String(254), nullable=False, unique=True),
    Column("estado", String(100)),
    Column("cidade", String(150)),
    Column("admin", Boolean, nullable=False, default=False),
    Column("status_questionario", String(30), nullable=False, default="Não Respondido"),
    Column("score_esg", Double, nullable=False, default=0),
    Column("trust_score", Double, nullable=False, default=0),
    Column("reputacao", Integer, nullable=False, default=0),
    Column("grau_escolaridade", String(100)),
    Column("faixa_etaria", String(50)),
    Column("situacao_profissional", String(100)),
    Column("tipo_moradia", String(100)),
    Column("pessoas_familia", String(50)),
    Column("foto_perfil", String(500)),
    _criado_em(),
    **_opcoes,
)

# Credenciais ficam separadas para nunca saírem junto com os dados do perfil
credenciais = Table(
    "credenciais", metadata,
    Column("user_id", String(36), primary_key=True),
    Column("email", String(254), nullable=False, unique=True),
    Column("senha_hash", String(100), nullable=False),
    Column("email_confirmado", Boolean, nullable=False, default=False),
    **_opcoes,
)

auth_tokens = Table(
    "auth_tokens", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    _fk_usuario("user_id", nullable=False),
    Column("tipo", String(30), nullable=False),
    Column("codigo", String(64), nullable=False, index=True),
    Column("expires_at", DateTime, nullable=False),
    Column("usado", Boolean, nullable=False, default=False),
    _criado_em(),
    **_opcoes,
)

parametros = Table(
    "parametros", metadata,
    Column("id", String(100), primary_key=True),
    Column("conteudo", Text, nullable=False),
    **_opcoes,
)

perguntas = Table(
    "perguntas", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("indice", Integer, nullable=False),
    Column("ativa", Boolean, nullable=False, default=True),
    Column("eixo_esg", String(100), nullable=False),
    Column("tema", String(200), nullable=False),
    Column("pergunta", Text, nullable=False),
    Column("exemplo", Text),
    _criado_em(),
    **_opcoes,
)

respostas_perguntas = Table(
    "respostas_perguntas", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    _fk_usuario("respondido_por", nullable=False),
    # Pergunta já respondida não pode ser apagada (deve ser inativada)
    Column("id_pergunta", Integer, ForeignKey("perguntas.id"), nullable=False),
    Column("pontuacao", Integer, nullable=False),
    _criado_em(),
    UniqueConstraint("respondido_por", "id_pergunta", name="uq_resposta"),
    **_opcoes,
)

evidencias = Table(
    "evidencias", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("id_resposta", Integer,
           ForeignKey("respostas_perguntas.id", ondelete="CASCADE"), nullable=False),
    Column("evidencia", String(500), nullable=False),
    Column("pontuacao", Double, nullable=False),
    _criado_em(),
    **_opcoes,
)

validacoes = Table(
    "validacoes", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("id_resposta", Integer,
           ForeignKey("respostas_perguntas.id", ondelete="CASCADE"), nullable=False),
    Column("pedido_por", String(254), nullable=False, index=True),
    Column("avaliador", String(254), nullable=False, index=True),
    Column("validado", String(20), nullable=False, default="pendente"),
    Column("pontuacao", Double, nullable=False, default=0),
    _criado_em(),
    **_opcoes,
)

convites = Table(
    "convites", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    _fk_usuario("remetente", nullable=False),
    Column("destinatario", String(254), nullable=False, index=True),
    Column("status", String(30), nullable=False, default="Pendente"),
    Column("dt_envio", Date, nullable=False),
    _criado_em(),
    **_opcoes,
)

bugs = Table(
    "bugs", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    _fk_usuario("user_id", nullable=False),
    Column("titulo", String(200), nullable=False),
    Column("descricao", Text, nullable=False),
    Column("print", String(500)),
    Column("status", String(30), nullable=False, default="pendente"),
    _criado_em(),
    **_opcoes,
)
