"""accounts use an email address in place of a mobile number"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def _need_empty() -> None:
    # a number cannot be turned into an address, or back
    if op.get_bind().scalar(sa.text("select count(*) from users")):
        raise RuntimeError("There are accounts in the database. Decide what happens to them before running this migration.")
    op.execute("delete from one_time_codes")


def upgrade() -> None:
    _need_empty()
    op.alter_column('users', 'phone', new_column_name='email', type_=sa.String(254), existing_type=sa.String(10), existing_nullable=False)
    op.alter_column('one_time_codes', 'phone_key', new_column_name='email_key', existing_type=sa.String(64), existing_nullable=False)
    op.execute("alter index ix_one_time_codes_phone_key rename to ix_one_time_codes_email_key")


def downgrade() -> None:
    _need_empty()
    op.alter_column('users', 'email', new_column_name='phone', type_=sa.String(10), existing_type=sa.String(254), existing_nullable=False)
    op.alter_column('one_time_codes', 'email_key', new_column_name='phone_key', existing_type=sa.String(64), existing_nullable=False)
    op.execute("alter index ix_one_time_codes_email_key rename to ix_one_time_codes_phone_key")
