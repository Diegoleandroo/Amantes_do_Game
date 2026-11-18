"""Jogar pelo PC: emuladores de cada usuário e onde cada jogo está instalado.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    existentes = set(sa.inspect(op.get_bind()).get_table_names())
    if "emulador" not in existentes:  # banco adotado pode já ter as tabelas
        op.create_table(
            "emulador",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
            sa.Column("nome", sa.String(80), nullable=False),
            sa.Column("caminho", sa.String(1024), nullable=False),
            sa.Column("argumentos", sa.String(300), nullable=False),
        )
    if "instalacao" not in existentes:
        op.create_table(
            "instalacao",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
            sa.Column("jogo_id", sa.Integer(), sa.ForeignKey("jogo.id"), nullable=False),
            sa.Column("tipo", sa.String(10), nullable=False),
            sa.Column("caminho", sa.String(1024), nullable=False),
            sa.Column("emulador_id", sa.Integer(), sa.ForeignKey("emulador.id"), nullable=True),
            sa.UniqueConstraint("usuario_id", "jogo_id"),
        )


def downgrade() -> None:
    op.drop_table("instalacao")
    op.drop_table("emulador")
