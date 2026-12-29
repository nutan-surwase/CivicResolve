"""Create the remaining inventoried CivicResolve tables.

This revision completes the source-code-inventoried table set. It is still a
new-database schema foundation, not a production data-copy or cutover script.
"""
from alembic import op
from database import Base
import models  # noqa: F401 - populate metadata

revision = "20261229_02"
down_revision = "20261229_01"
branch_labels = None
depends_on = None

_CORE_TABLES = {"grievances", "audit"}


def upgrade() -> None:
    bind = op.get_bind()
    for table in Base.metadata.sorted_tables:
        if table.name not in _CORE_TABLES:
            table.create(bind=bind, checkfirst=False)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(Base.metadata.sorted_tables):
        if table.name not in _CORE_TABLES:
            table.drop(bind=bind, checkfirst=False)
