"""reader accounts, sessions and one-time codes"""
import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('users',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('name', sa.String(80), nullable=False),
        sa.Column('phone', sa.String(10), nullable=False, unique=True),
        sa.Column('password_hash', sa.String(120), nullable=False),
        sa.Column('failed_logins', sa.Integer(), nullable=False),
        sa.Column('locked_until', sa.DateTime(timezone=True)),
        sa.Column('last_login_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('user_sessions',
        sa.Column('key_hash', sa.String(64), primary_key=True),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_user_sessions_user_id', 'user_sessions', ['user_id'])
    op.create_table('one_time_codes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('phone_key', sa.String(64), nullable=False),
        sa.Column('purpose', sa.String(12), nullable=False),
        sa.Column('code_hash', sa.String(64), nullable=False),
        sa.Column('tries', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_one_time_codes_phone_key', 'one_time_codes', ['phone_key'])
    op.create_index('ix_one_time_codes_created_at', 'one_time_codes', ['created_at'])


def downgrade() -> None:
    op.drop_table('one_time_codes')
    op.drop_table('user_sessions')
    op.drop_table('users')
