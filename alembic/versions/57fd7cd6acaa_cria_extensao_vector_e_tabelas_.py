"""cria extensao vector e tabelas documento chunk

Revision ID: 57fd7cd6acaa
Revises: 
Create Date: 2026-08-07 11:25:26.806880

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from core.config import settings

# revision identifiers, used by Alembic.
revision: str = '57fd7cd6acaa'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "documento",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("titulo", sa.String(length=255), nullable=False),
        sa.Column("dominio", sa.String(length=30), nullable=False),
        sa.Column("empresa_id", sa.Integer(), nullable=True),
        sa.Column("conteudo_original", sa.Text(), nullable=False),
        sa.Column("origem", sa.String(length=20), nullable=False, server_default="manual"),
        sa.Column("hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_documento_dominio", "documento", ["dominio"])
    op.create_index("ix_documento_empresa_id", "documento", ["empresa_id"])
    op.create_index("ix_documento_hash", "documento", ["hash"])

    op.create_table(
        "chunk",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "documento_id",
            sa.Integer(),
            sa.ForeignKey("documento.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("dominio", sa.String(length=30), nullable=False),
        sa.Column("empresa_id", sa.Integer(), nullable=True),
        sa.Column("conteudo", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(settings.EMBEDDING_DIMENSIONS), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_chunk_documento_id", "chunk", ["documento_id"])
    op.create_index("ix_chunk_dominio", "chunk", ["dominio"])
    op.create_index("ix_chunk_empresa_id", "chunk", ["empresa_id"])
    op.execute(
        "CREATE INDEX ix_chunk_embedding_hnsw ON chunk "
        "USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("chunk")
    op.drop_table("documento")
