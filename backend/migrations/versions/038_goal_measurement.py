"""Explicit KPI measurement; preserve all legacy values and check-ins."""
from alembic import op
import sqlalchemy as sa

revision = '038_goal_measurement'
down_revision = '037_performance_assessments'
branch_labels = None
depends_on = None

CONSTRAINT = "(measurement_type = 'qualitative' AND target_value IS NULL AND current_value IS NULL AND progress_percent IS NULL) OR (measurement_type = 'quantitative' AND target_value IS NOT NULL AND current_value IS NOT NULL AND progress_percent IS NOT NULL AND ((direction = 'higher' AND target_value > COALESCE(baseline,0)) OR (direction = 'lower' AND baseline IS NOT NULL AND baseline > target_value)))"


def upgrade():
    op.add_column('goals', sa.Column('measurement_type', sa.String(20), nullable=False, server_default='quantitative'))
    op.add_column('goals', sa.Column('direction', sa.String(10), nullable=False, server_default='higher'))
    op.add_column('goals', sa.Column('baseline', sa.Numeric(14, 2)))
    op.add_column('goals', sa.Column('measurement_method', sa.Text()))
    op.drop_constraint('ck_goals_target_positive', 'goals', type_='check')
    for table, columns in [('goals', ['target_value', 'current_value', 'progress_percent']), ('goal_check_ins', ['current_value', 'progress_percent'])]:
        for column in columns:
            op.alter_column(table, column, nullable=True)
    op.create_check_constraint('ck_goals_target_positive', 'goals', CONSTRAINT)


def downgrade():
    bind = op.get_bind()
    incompatible = bind.execute(sa.text("SELECT 1 FROM goals WHERE measurement_type <> 'quantitative' OR direction <> 'higher' OR baseline IS NOT NULL OR measurement_method IS NOT NULL LIMIT 1")).first()
    null_history = bind.execute(sa.text('SELECT 1 FROM goal_check_ins WHERE current_value IS NULL OR progress_percent IS NULL LIMIT 1')).first()
    if incompatible or null_history:
        raise RuntimeError('Refusing lossy goal measurement downgrade')
    op.drop_constraint('ck_goals_target_positive', 'goals', type_='check')
    for table, columns in [('goals', ['target_value', 'current_value', 'progress_percent']), ('goal_check_ins', ['current_value', 'progress_percent'])]:
        for column in columns:
            op.alter_column(table, column, nullable=False)
    op.create_check_constraint('ck_goals_target_positive', 'goals', 'target_value > 0')
    for column in ['measurement_method', 'baseline', 'direction', 'measurement_type']:
        op.drop_column('goals', column)
