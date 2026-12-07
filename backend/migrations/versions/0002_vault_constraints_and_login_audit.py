"""vault constraints and login audit

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-07 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_AUDIT_ACTIONS = ("LOGIN", "LOGIN_FAILED")


def _is_postgresql() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if _is_postgresql():
        # Novos valores do enum de ações. O PostgreSQL não permite removê-los
        # depois, por isso o downgrade os mantém.
        for value in NEW_AUDIT_ACTIONS:
            op.execute(f"ALTER TYPE auditaction ADD VALUE IF NOT EXISTS '{value}'")

        # Excluir uma credencial ou categoria deixa a referência vazia, em vez
        # de falhar. O SQLite não aplica chaves estrangeiras por padrão, e o
        # código da API faz o mesmo, então a troca só é necessária aqui.
        op.drop_constraint('audit_logs_credential_id_fkey', 'audit_logs', type_='foreignkey')
        op.create_foreign_key('audit_logs_credential_id_fkey', 'audit_logs', 'credentials',
                              ['credential_id'], ['id'], ondelete='SET NULL')
        op.drop_constraint('credentials_category_id_fkey', 'credentials', type_='foreignkey')
        op.create_foreign_key('credentials_category_id_fkey', 'credentials', 'categories',
                              ['category_id'], ['id'], ondelete='SET NULL')

    op.add_column('audit_logs', sa.Column('credential_title', sa.String(), nullable=True))
    op.create_index(op.f('ix_audit_logs_timestamp'), 'audit_logs', ['timestamp'], unique=False)
    op.create_index(op.f('ix_credentials_user_id'), 'credentials', ['user_id'], unique=False)

    # batch: no SQLite, criar uma restrição exige recriar a tabela.
    with op.batch_alter_table('categories') as batch:
        batch.create_unique_constraint('uq_categories_user_id_name', ['user_id', 'name'])


def downgrade() -> None:
    with op.batch_alter_table('categories') as batch:
        batch.drop_constraint('uq_categories_user_id_name', type_='unique')

    op.drop_index(op.f('ix_credentials_user_id'), table_name='credentials')
    op.drop_index(op.f('ix_audit_logs_timestamp'), table_name='audit_logs')
    op.drop_column('audit_logs', 'credential_title')

    if _is_postgresql():
        op.drop_constraint('credentials_category_id_fkey', 'credentials', type_='foreignkey')
        op.create_foreign_key('credentials_category_id_fkey', 'credentials', 'categories',
                              ['category_id'], ['id'])
        op.drop_constraint('audit_logs_credential_id_fkey', 'audit_logs', type_='foreignkey')
        op.create_foreign_key('audit_logs_credential_id_fkey', 'audit_logs', 'credentials',
                              ['credential_id'], ['id'])
