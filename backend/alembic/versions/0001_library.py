"""Create Pivônauta library tables.

Revision ID: 0001_library
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision = "0001_library"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("pivonauta_users",
        sa.Column("id",sa.String(36),primary_key=True),
        sa.Column("issuer",sa.String(255),nullable=False),
        sa.Column("subject",sa.String(255),nullable=False),
        sa.Column("email",sa.String(320),unique=True),
        sa.Column("name",sa.String(120),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),
        sa.UniqueConstraint("issuer","subject",name="uq_pivonauta_identity"))
    op.create_table("pivonauta_models",
        sa.Column("id",sa.String(36),primary_key=True),
        sa.Column("owner_id",sa.String(36),sa.ForeignKey("pivonauta_users.id"),nullable=False),
        sa.Column("name",sa.String(120),nullable=False),
        sa.Column("sense",sa.String(3),nullable=False),
        sa.Column("schema_version",sa.Integer(),nullable=False),
        sa.Column("payload",sa.JSON().with_variant(JSONB,"postgresql"),nullable=False),
        sa.Column("revision",sa.Integer(),nullable=False),
        sa.Column("source_id",sa.String(120)),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("deleted_at",sa.DateTime(timezone=True)),
        sa.UniqueConstraint("owner_id","source_id",name="uq_pivonauta_source"))
    op.create_index("ix_pivonauta_models_owner_id","pivonauta_models",["owner_id"])
    op.create_index("ix_pivonauta_models_listing","pivonauta_models",["owner_id","updated_at"])
    op.create_table("pivonauta_model_shares",
        sa.Column("model_id",sa.String(36),sa.ForeignKey("pivonauta_models.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("recipient_id",sa.String(36),sa.ForeignKey("pivonauta_users.id"),primary_key=True),
        sa.Column("permission",sa.String(8),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_pivonauta_shares_recipient","pivonauta_model_shares",["recipient_id"])

def downgrade():
    op.drop_index("ix_pivonauta_shares_recipient",table_name="pivonauta_model_shares")
    op.drop_table("pivonauta_model_shares")
    op.drop_index("ix_pivonauta_models_listing",table_name="pivonauta_models")
    op.drop_index("ix_pivonauta_models_owner_id",table_name="pivonauta_models")
    op.drop_table("pivonauta_models")
    op.drop_table("pivonauta_users")
