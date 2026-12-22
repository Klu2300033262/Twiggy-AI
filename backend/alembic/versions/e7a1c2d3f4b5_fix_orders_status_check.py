"""fix ck_orders_status constraint for uppercase lifecycle states

Revision ID: e7a1c2d3f4b5
Revises: b331915fdbd0
Create Date: 2026-12-22 10:32:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "e7a1c2d3f4b5"
down_revision: Union[str, None] = "b331915fdbd0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE orders DROP CONSTRAINT IF EXISTS ck_orders_status")
    op.execute(
        "ALTER TABLE orders ADD CONSTRAINT ck_orders_status "
        "CHECK (status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE orders DROP CONSTRAINT IF EXISTS ck_orders_status")
    op.execute(
        "ALTER TABLE orders ADD CONSTRAINT ck_orders_status "
        "CHECK (status IN ('pending_confirmation', 'confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled'))"
    )
