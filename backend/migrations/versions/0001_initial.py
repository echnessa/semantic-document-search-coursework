"""Initial schema with pgvector and search indexes.

Revision ID: 0001_initial
Revises:
"""
from alembic import op
from app.db import Base
from app import models

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(bind=op.get_bind())
    op.execute("INSERT INTO corpora (id, name) VALUES (1, 'Основной корпус') ON CONFLICT (id) DO NOTHING")
    op.execute("SELECT setval(pg_get_serial_sequence('corpora', 'id'), (SELECT MAX(id) FROM corpora))")


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
