"""Lançamentos passam a guardar o link do trailer (trailer_url).

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "trailer_url" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("lancamento")}:
        return  # banco adotado que já tinha a coluna
    with op.batch_alter_table("lancamento") as tabela:
        tabela.add_column(sa.Column("trailer_url", sa.String(300), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("lancamento") as tabela:
        tabela.drop_column("trailer_url")
