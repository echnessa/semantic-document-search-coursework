"""Remove the legacy empty default corpus without touching user data.

Revision ID: 0002_remove_empty_default_corpus
Revises: 0001_initial
"""
from alembic import op

revision = "0002_remove_empty_default_corpus"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        DELETE FROM corpora AS c
        WHERE c.name = 'Основной корпус'
          AND NOT EXISTS (SELECT 1 FROM documents WHERE corpus_id = c.id)
    """)


def downgrade():
    # Do not recreate automatically deleted user data.
    pass
