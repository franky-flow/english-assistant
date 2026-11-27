"""entries.kind fits "translate"

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-27 12:00:00
"""

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("entries") as batch:
        batch.alter_column("kind", existing_type=sa.String(length=8), type_=sa.String(length=16))


def downgrade() -> None:
    op.execute("DELETE FROM entries WHERE kind = 'translate'")
    with op.batch_alter_table("entries") as batch:
        batch.alter_column("kind", existing_type=sa.String(length=16), type_=sa.String(length=8))
