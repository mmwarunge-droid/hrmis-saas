"""Private performance records. All access requires assignment-level policy.

No response serializer belongs on Employee or the general directory API.
"""
from app.extensions import db
from app.models.base import GUID, TenantMixin, TimestampMixin, uuid_pk


def identity():
    return db.Column(GUID(), primary_key=True, default=uuid_pk)


def tenant_reference(column, table, name):
    return db.ForeignKeyConstraint(
        ['tenant_id', column], [f'{table}.tenant_id', f'{table}.id'],
        name=name, ondelete='RESTRICT',
    )


class PerformanceTemplate(db.Model, TenantMixin, TimestampMixin):
    __tablename__ = 'performance_templates'
    id = identity()
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False, default='')
    archived_at = db.Column(db.DateTime)
    __table_args__ = (db.UniqueConstraint('tenant_id', 'id'),)


class PerformanceTemplateVersion(db.Model, TenantMixin, TimestampMixin):
    __tablename__ = 'performance_template_versions'
    id = identity()
    template_id = db.Column(GUID(), nullable=False)
    number = db.Column(db.Integer, nullable=False)
    state = db.Column(db.String(20), nullable=False, default='draft')
    revision = db.Column(db.Integer, nullable=False, default=1)
    questions = db.Column(db.JSON, nullable=False, default=list)
    preview_digest = db.Column(db.String(64))
    published_at = db.Column(db.DateTime)
    __table_args__ = (
        db.UniqueConstraint('tenant_id', 'id'),
        db.UniqueConstraint('template_id', 'number'),
        tenant_reference('template_id', 'performance_templates', 'fk_pv_template'),
        db.CheckConstraint("state IN ('draft','published')", name='ck_pv_state'),
    )


class PerformanceReviewCycle(db.Model, TenantMixin, TimestampMixin):
    __tablename__ = 'performance_review_cycles'
    id = identity()
    version_id = db.Column(GUID(), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    period_start = db.Column(db.Date, nullable=False)
    period_end = db.Column(db.Date, nullable=False)
    opens_at = db.Column(db.DateTime, nullable=False)
    employee_deadline = db.Column(db.DateTime, nullable=False)
    manager_deadline = db.Column(db.DateTime, nullable=False)
    timezone = db.Column(db.String(80), nullable=False, default='UTC')
    state = db.Column(db.String(20), nullable=False, default='draft')
    late_policy = db.Column(db.String(20), nullable=False, default='allow')
    feedback_policy = db.Column(db.String(20), nullable=False, default='completed')
    reminder_offsets = db.Column(db.JSON, nullable=False, default=list)
    reminders_enabled = db.Column(db.Boolean, nullable=False, default=False)
    deadline_revision = db.Column(db.Integer, nullable=False, default=1)
    revision = db.Column(db.Integer, nullable=False, default=1)
    population = db.Column(db.JSON, nullable=False, default=list)
    goal_ids = db.Column(db.JSON, nullable=False, default=list)
    preview_digest = db.Column(db.String(64))
    __table_args__ = (
        db.UniqueConstraint('tenant_id', 'id'),
        tenant_reference('version_id', 'performance_template_versions', 'fk_pc_version'),
        db.CheckConstraint("state IN ('draft','published','closed','cancelled')", name='ck_pc_state'),
        db.CheckConstraint('period_start <= period_end', name='ck_pc_period'),
        db.CheckConstraint('opens_at <= employee_deadline AND employee_deadline <= manager_deadline', name='ck_pc_deadlines'),
        db.CheckConstraint("late_policy IN ('allow','block')", name='ck_pc_late'),
        db.CheckConstraint("feedback_policy IN ('completed','hr_only')", name='ck_pc_feedback'),
        db.Index('ix_pc_employee_due', 'tenant_id', 'state', 'employee_deadline'),
        db.Index('ix_pc_manager_due', 'tenant_id', 'state', 'manager_deadline'),
    )


class PerformanceAssignment(db.Model, TenantMixin, TimestampMixin):
    __tablename__ = 'performance_assignments'
    id = identity()
    cycle_id = db.Column(GUID(), nullable=False)
    employee_id = db.Column(GUID(), nullable=False)
    reviewer_employee_id = db.Column(GUID(), nullable=False)
    subject_user_id = db.Column(GUID(), db.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    reviewer_user_id = db.Column(GUID(), db.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    state = db.Column(db.String(30), nullable=False, default='not_started')
    round = db.Column(db.Integer, nullable=False, default=1)
    revision = db.Column(db.Integer, nullable=False, default=1)
    reviewer_revision = db.Column(db.Integer, nullable=False, default=1)
    delegated = db.Column(db.Boolean, nullable=False, default=False)
    employee_snapshot = db.Column(db.JSON, nullable=False)
    __table_args__ = (
        db.UniqueConstraint('tenant_id', 'id'),
        db.UniqueConstraint('cycle_id', 'employee_id'),
        tenant_reference('cycle_id', 'performance_review_cycles', 'fk_pa_cycle'),
        tenant_reference('employee_id', 'employees', 'fk_pa_employee'),
        tenant_reference('reviewer_employee_id', 'employees', 'fk_pa_reviewer'),
        db.CheckConstraint("state IN ('not_started','employee_in_progress','awaiting_manager','manager_in_progress','completed','cancelled')", name='ck_pa_state'),
        db.CheckConstraint('employee_id <> reviewer_employee_id', name='ck_pa_distinct'),
        db.Index('ix_pa_employee', 'tenant_id', 'employee_id', 'cycle_id'),
        db.Index('ix_pa_reviewer', 'tenant_id', 'reviewer_user_id', 'state'),
        db.Index('ix_pa_cycle', 'tenant_id', 'cycle_id', 'state'),
    )


class PerformanceResponse(db.Model, TenantMixin, TimestampMixin):
    __tablename__ = 'performance_responses'
    id = identity()
    assignment_id = db.Column(GUID(), nullable=False)
    round = db.Column(db.Integer, nullable=False)
    stage = db.Column(db.String(20), nullable=False)
    state = db.Column(db.String(20), nullable=False, default='draft')
    revision = db.Column(db.Integer, nullable=False, default=1)
    actor_user_id = db.Column(GUID(), db.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    actor_employee_id = db.Column(GUID(), nullable=False)
    answers = db.Column(db.JSON, nullable=False, default=dict)
    goal_outcomes = db.Column(db.JSON, nullable=False, default=dict)
    submitted_at = db.Column(db.DateTime)
    __table_args__ = (
        db.UniqueConstraint('tenant_id', 'id'),
        db.UniqueConstraint('assignment_id', 'round', 'stage'),
        tenant_reference('assignment_id', 'performance_assignments', 'fk_pr_assignment'),
        tenant_reference('actor_employee_id', 'employees', 'fk_pr_actor'),
        db.CheckConstraint("stage IN ('employee','manager')", name='ck_pr_stage'),
        db.CheckConstraint("state IN ('draft','submitted','superseded')", name='ck_pr_state'),
        db.CheckConstraint("state <> 'submitted' OR submitted_at IS NOT NULL", name='ck_pr_submitted'),
    )


class PerformanceGoalSnapshot(db.Model, TenantMixin, TimestampMixin):
    __tablename__ = 'performance_goal_snapshots'
    id = identity()
    assignment_id = db.Column(GUID(), nullable=False)
    goal_id = db.Column(GUID(), nullable=False)
    definition = db.Column(db.JSON, nullable=False)
    __table_args__ = (
        db.UniqueConstraint('tenant_id', 'id'),
        db.UniqueConstraint('assignment_id', 'goal_id'),
        tenant_reference('assignment_id', 'performance_assignments', 'fk_pg_assignment'),
        tenant_reference('goal_id', 'goals', 'fk_pg_goal'),
    )


class PerformanceNotificationDelivery(db.Model, TenantMixin, TimestampMixin):
    __tablename__ = 'performance_notification_deliveries'
    id = identity()
    assignment_id = db.Column(GUID(), nullable=False)
    event_key = db.Column(db.String(240), nullable=False)
    recipient_id = db.Column(GUID(), db.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    stage = db.Column(db.String(20), nullable=False)
    due_at = db.Column(db.DateTime, nullable=False)
    next_attempt_at = db.Column(db.DateTime, nullable=False)
    state = db.Column(db.String(20), nullable=False, default='pending')
    attempts = db.Column(db.Integer, nullable=False, default=0)
    failure_code = db.Column(db.String(80))
    notification_id = db.Column(GUID(), db.ForeignKey('notifications.id', ondelete='SET NULL'))
    __table_args__ = (
        db.UniqueConstraint('tenant_id', 'event_key'),
        tenant_reference('assignment_id', 'performance_assignments', 'fk_pd_assignment'),
        db.CheckConstraint("state IN ('pending','sent','cancelled','failed')", name='ck_pd_state'),
        db.CheckConstraint("stage IN ('employee','manager')", name='ck_pd_stage'),
        db.Index('ix_pd_due', 'state', 'next_attempt_at'),
    )
