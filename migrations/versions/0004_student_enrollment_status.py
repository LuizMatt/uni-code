"""add enrollment status column to students

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE: list[str] = [
    """
    ALTER TABLE students
        ADD COLUMN status TEXT NOT NULL DEFAULT 'active'
        CONSTRAINT ck_students_status CHECK (status IN ('active', 'locked'))
    """,
]

DOWNGRADE: list[str] = [
    "ALTER TABLE students DROP COLUMN status",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
