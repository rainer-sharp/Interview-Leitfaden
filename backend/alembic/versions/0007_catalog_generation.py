"""KI-Entwurf von Fragenkatalogen je Gruppe."""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catalog_generation",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("group_id", sa.Integer, sa.ForeignKey("group.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("anzahl", sa.Integer, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("prompt", sa.Text, nullable=False),
        sa.Column("fehler", sa.Text, nullable=False),
        sa.Column("hinweise", sa.Text, nullable=False),
        sa.Column("modell", sa.String(300), nullable=False),
        sa.Column(
            "questionnaire_id", sa.Integer, sa.ForeignKey("questionnaire.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("fragen", sa.Integer, nullable=False),
        sa.Column("gestartet_am", sa.DateTime, nullable=True),
        sa.Column("fertig_am", sa.DateTime, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("catalog_generation")
