"""Add private assessment records, preserving existing goal semantics."""
from alembic import op
import sqlalchemy as sa
from app.models.base import GUID

revision = '037_performance_assessments'
down_revision = '036_private_form_drafts'
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint('uq_employee_tenant_id', 'employees', ['tenant_id', 'id'])
    op.create_unique_constraint('uq_goal_tenant_id', 'goals', ['tenant_id', 'id'])
    op.create_table('performance_templates',
    sa.Column('id', GUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('archived_at', sa.DateTime(), nullable=True),
    sa.Column('tenant_id', GUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'id')
    )
    op.create_index(op.f('ix_performance_templates_tenant_id'), 'performance_templates', ['tenant_id'], unique=False)
    op.create_table('performance_template_versions',
    sa.Column('id', GUID(), nullable=False),
    sa.Column('template_id', GUID(), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('questions', sa.JSON(), nullable=False),
    sa.Column('preview_digest', sa.String(length=64), nullable=True),
    sa.Column('published_at', sa.DateTime(), nullable=True),
    sa.Column('tenant_id', GUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("state IN ('draft','published')", name='ck_pv_state'),
    sa.ForeignKeyConstraint(['tenant_id', 'template_id'], ['performance_templates.tenant_id', 'performance_templates.id'], name='fk_pv_template', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('template_id', 'number'),
    sa.UniqueConstraint('tenant_id', 'id')
    )
    op.create_index(op.f('ix_performance_template_versions_tenant_id'), 'performance_template_versions', ['tenant_id'], unique=False)
    op.create_table('performance_review_cycles',
    sa.Column('id', GUID(), nullable=False),
    sa.Column('version_id', GUID(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=False),
    sa.Column('period_end', sa.Date(), nullable=False),
    sa.Column('opens_at', sa.DateTime(), nullable=False),
    sa.Column('employee_deadline', sa.DateTime(), nullable=False),
    sa.Column('manager_deadline', sa.DateTime(), nullable=False),
    sa.Column('timezone', sa.String(length=80), nullable=False),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.Column('late_policy', sa.String(length=20), nullable=False),
    sa.Column('feedback_policy', sa.String(length=20), nullable=False),
    sa.Column('reminder_offsets', sa.JSON(), nullable=False),
    sa.Column('reminders_enabled', sa.Boolean(), nullable=False),
    sa.Column('deadline_revision', sa.Integer(), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('population', sa.JSON(), nullable=False),
    sa.Column('goal_ids', sa.JSON(), nullable=False),
    sa.Column('preview_digest', sa.String(length=64), nullable=True),
    sa.Column('tenant_id', GUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("feedback_policy IN ('completed','hr_only')", name='ck_pc_feedback'),
    sa.CheckConstraint("late_policy IN ('allow','block')", name='ck_pc_late'),
    sa.CheckConstraint("state IN ('draft','published','closed','cancelled')", name='ck_pc_state'),
    sa.CheckConstraint('opens_at <= employee_deadline AND employee_deadline <= manager_deadline', name='ck_pc_deadlines'),
    sa.CheckConstraint('period_start <= period_end', name='ck_pc_period'),
    sa.ForeignKeyConstraint(['tenant_id', 'version_id'], ['performance_template_versions.tenant_id', 'performance_template_versions.id'], name='fk_pc_version', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'id')
    )
    op.create_index('ix_pc_employee_due', 'performance_review_cycles', ['tenant_id', 'state', 'employee_deadline'], unique=False)
    op.create_index('ix_pc_manager_due', 'performance_review_cycles', ['tenant_id', 'state', 'manager_deadline'], unique=False)
    op.create_index(op.f('ix_performance_review_cycles_tenant_id'), 'performance_review_cycles', ['tenant_id'], unique=False)
    op.create_table('performance_assignments',
    sa.Column('id', GUID(), nullable=False),
    sa.Column('cycle_id', GUID(), nullable=False),
    sa.Column('employee_id', GUID(), nullable=False),
    sa.Column('reviewer_employee_id', GUID(), nullable=False),
    sa.Column('subject_user_id', GUID(), nullable=False),
    sa.Column('reviewer_user_id', GUID(), nullable=False),
    sa.Column('state', sa.String(length=30), nullable=False),
    sa.Column('round', sa.Integer(), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('reviewer_revision', sa.Integer(), nullable=False),
    sa.Column('delegated', sa.Boolean(), nullable=False),
    sa.Column('employee_snapshot', sa.JSON(), nullable=False),
    sa.Column('tenant_id', GUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("state IN ('not_started','employee_in_progress','awaiting_manager','manager_in_progress','completed','cancelled')", name='ck_pa_state'),
    sa.CheckConstraint('employee_id <> reviewer_employee_id', name='ck_pa_distinct'),
    sa.ForeignKeyConstraint(['reviewer_user_id'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['subject_user_id'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id', 'cycle_id'], ['performance_review_cycles.tenant_id', 'performance_review_cycles.id'], name='fk_pa_cycle', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id', 'employee_id'], ['employees.tenant_id', 'employees.id'], name='fk_pa_employee', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id', 'reviewer_employee_id'], ['employees.tenant_id', 'employees.id'], name='fk_pa_reviewer', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('cycle_id', 'employee_id'),
    sa.UniqueConstraint('tenant_id', 'id')
    )
    op.create_index('ix_pa_cycle', 'performance_assignments', ['tenant_id', 'cycle_id', 'state'], unique=False)
    op.create_index('ix_pa_employee', 'performance_assignments', ['tenant_id', 'employee_id', 'cycle_id'], unique=False)
    op.create_index('ix_pa_reviewer', 'performance_assignments', ['tenant_id', 'reviewer_user_id', 'state'], unique=False)
    op.create_index(op.f('ix_performance_assignments_tenant_id'), 'performance_assignments', ['tenant_id'], unique=False)
    op.create_table('performance_goal_snapshots',
    sa.Column('id', GUID(), nullable=False),
    sa.Column('assignment_id', GUID(), nullable=False),
    sa.Column('goal_id', GUID(), nullable=False),
    sa.Column('definition', sa.JSON(), nullable=False),
    sa.Column('tenant_id', GUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id', 'assignment_id'], ['performance_assignments.tenant_id', 'performance_assignments.id'], name='fk_pg_assignment', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id', 'goal_id'], ['goals.tenant_id', 'goals.id'], name='fk_pg_goal', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('assignment_id', 'goal_id'),
    sa.UniqueConstraint('tenant_id', 'id')
    )
    op.create_index(op.f('ix_performance_goal_snapshots_tenant_id'), 'performance_goal_snapshots', ['tenant_id'], unique=False)
    op.create_table('performance_notification_deliveries',
    sa.Column('id', GUID(), nullable=False),
    sa.Column('assignment_id', GUID(), nullable=False),
    sa.Column('event_key', sa.String(length=240), nullable=False),
    sa.Column('recipient_id', GUID(), nullable=False),
    sa.Column('stage', sa.String(length=20), nullable=False),
    sa.Column('due_at', sa.DateTime(), nullable=False),
    sa.Column('next_attempt_at', sa.DateTime(), nullable=False),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('failure_code', sa.String(length=80), nullable=True),
    sa.Column('notification_id', GUID(), nullable=True),
    sa.Column('tenant_id', GUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("stage IN ('employee','manager')", name='ck_pd_stage'),
    sa.CheckConstraint("state IN ('pending','sent','cancelled','failed')", name='ck_pd_state'),
    sa.ForeignKeyConstraint(['notification_id'], ['notifications.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['recipient_id'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id', 'assignment_id'], ['performance_assignments.tenant_id', 'performance_assignments.id'], name='fk_pd_assignment', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'event_key')
    )
    op.create_index('ix_pd_due', 'performance_notification_deliveries', ['state', 'next_attempt_at'], unique=False)
    op.create_index(op.f('ix_performance_notification_deliveries_tenant_id'), 'performance_notification_deliveries', ['tenant_id'], unique=False)
    op.create_table('performance_responses',
    sa.Column('id', GUID(), nullable=False),
    sa.Column('assignment_id', GUID(), nullable=False),
    sa.Column('round', sa.Integer(), nullable=False),
    sa.Column('stage', sa.String(length=20), nullable=False),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('actor_user_id', GUID(), nullable=False),
    sa.Column('actor_employee_id', GUID(), nullable=False),
    sa.Column('answers', sa.JSON(), nullable=False),
    sa.Column('goal_outcomes', sa.JSON(), nullable=False),
    sa.Column('submitted_at', sa.DateTime(), nullable=True),
    sa.Column('tenant_id', GUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("stage IN ('employee','manager')", name='ck_pr_stage'),
    sa.CheckConstraint("state <> 'submitted' OR submitted_at IS NOT NULL", name='ck_pr_submitted'),
    sa.CheckConstraint("state IN ('draft','submitted','superseded')", name='ck_pr_state'),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id', 'actor_employee_id'], ['employees.tenant_id', 'employees.id'], name='fk_pr_actor', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id', 'assignment_id'], ['performance_assignments.tenant_id', 'performance_assignments.id'], name='fk_pr_assignment', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('assignment_id', 'round', 'stage'),
    sa.UniqueConstraint('tenant_id', 'id')
    )
    op.create_index(op.f('ix_performance_responses_tenant_id'), 'performance_responses', ['tenant_id'], unique=False)

    # Migration-local grants: no dependency on future mutable RBAC defaults.
    import uuid
    bind = op.get_bind()
    defaults = {
        'self': ['SUPER_ADMIN', 'ORGANIZATION_OWNER', 'CLIENT_ADMIN', 'HR_CONSULTANT', 'MANAGER', 'EMPLOYEE'],
        'review': ['SUPER_ADMIN', 'MANAGER'],
        'admin': ['SUPER_ADMIN', 'ORGANIZATION_OWNER', 'CLIENT_ADMIN'],
        'read_all': ['SUPER_ADMIN', 'ORGANIZATION_OWNER', 'CLIENT_ADMIN', 'HR_CONSULTANT'],
        'reassign': ['SUPER_ADMIN', 'ORGANIZATION_OWNER', 'CLIENT_ADMIN'],
        'reopen': ['SUPER_ADMIN', 'ORGANIZATION_OWNER', 'CLIENT_ADMIN'],
    }
    for action, roles in defaults.items():
        pid = str(uuid.uuid4())
        bind.execute(sa.text("INSERT INTO permissions (id,code,description,created_at,updated_at) VALUES (:id,:code,:description,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"), {'id': pid, 'code': 'performance:' + action, 'description': 'Performance assessment ' + action})
        for role in roles:
            bind.execute(sa.text("INSERT INTO role_permissions (id,role_id,permission_id,created_at,updated_at) SELECT :id,id,:pid,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP FROM roles WHERE name=:role"), {'id': str(uuid.uuid4()), 'pid': pid, 'role': role})


def downgrade():
    bind = op.get_bind()
    tables = ['performance_notification_deliveries', 'performance_responses', 'performance_goal_snapshots', 'performance_assignments', 'performance_review_cycles', 'performance_template_versions', 'performance_templates']
    for table in tables:
        if bind.execute(sa.text('SELECT 1 FROM ' + table + ' LIMIT 1')).first():
            raise RuntimeError('Refusing to delete performance history; retain schema for application rollback')
    codes = "('performance:self','performance:review','performance:admin','performance:read_all','performance:reassign','performance:reopen')"
    bind.execute(sa.text('DELETE FROM role_permissions WHERE permission_id IN (SELECT id FROM permissions WHERE code IN ' + codes + ')'))
    bind.execute(sa.text('DELETE FROM permissions WHERE code IN ' + codes))
    for table in tables:
        op.drop_table(table)
    op.drop_constraint('uq_goal_tenant_id', 'goals', type_='unique')
    op.drop_constraint('uq_employee_tenant_id', 'employees', type_='unique')
