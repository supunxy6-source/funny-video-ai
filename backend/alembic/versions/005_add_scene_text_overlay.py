"""
Add text_overlay column to scenes table.

Persists hook and pattern-interrupt on-screen overlay text from generated scripts
so the video compositor always renders Frame-0 scroll-stoppers and debate hooks.

Revision ID: 005_add_scene_text_overlay
Revises: 004_add_script_video_format
Create Date: 2026-11-30
"""

from alembic import op
import sqlalchemy as sa

revision = "005_add_scene_text_overlay"
down_revision = "004_add_script_video_format"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "scenes",
        sa.Column("text_overlay", sa.String(255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("scenes", "text_overlay")
