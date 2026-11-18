"""Usuário passa a ter foto de perfil (nome do arquivo guardado na pasta de fotos).

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "foto" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("usuario")}:
        return  # banco adotado que já tinha a coluna
    with op.batch_alter_table("usuario") as tabela:  # batch: o SQLite não altera tabela direto
        tabela.add_column(sa.Column("foto", sa.String(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("usuario") as tabela:
        tabela.drop_column("foto")
