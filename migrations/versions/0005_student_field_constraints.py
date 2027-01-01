"""add format and length check constraints to students

Revision ID: 0005
Revises: 0004
Create Date: 2027-01-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE: list[str] = [
    r"""
    ALTER TABLE students
        ADD CONSTRAINT ck_students_registration_format
            CHECK (registration ~ '^[0-9]{1,20}$'),
        ADD CONSTRAINT ck_students_email_length
            CHECK (char_length(email) <= 254 AND email !~ '[\x01-\x1f\x7f]'),
        ADD CONSTRAINT ck_students_name_valid
            CHECK (name IS NULL OR (char_length(name) <= 120 AND name !~ '[\x01-\x1f\x7f]')),
        ADD CONSTRAINT ck_students_class_group_valid
            CHECK (
                class_group IS NULL
                OR (
                    char_length(class_group) <= 40
                    AND position('/' IN class_group) = 0
                    AND class_group !~ '[\x01-\x1f\x7f]'
                )
            )
    """,
]

DOWNGRADE: list[str] = [
    """
    ALTER TABLE students
        DROP CONSTRAINT ck_students_class_group_valid,
        DROP CONSTRAINT ck_students_name_valid,
        DROP CONSTRAINT ck_students_email_length,
        DROP CONSTRAINT ck_students_registration_format
    """,
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
