"""Lançamentos passam a guardar a página do jogo na loja (pagina_url).

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "pagina_url" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("lancamento")}:
        return  # banco adotado que já tinha a coluna
    with op.batch_alter_table("lancamento") as tabela:
        tabela.add_column(sa.Column("pagina_url", sa.String(300), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("lancamento") as tabela:
        tabela.drop_column("pagina_url")
