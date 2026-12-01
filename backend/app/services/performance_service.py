"""Transactional assessment workflow; callers commit once after successful work."""
from datetime import timedelta, timezone
from uuid import UUID

from sqlalchemy import func

from app.extensions import db
from app.models import (
    AuditLog, Employee, Goal, Tenant, User, PerformanceTemplate as Template,
    PerformanceTemplateVersion as Version, PerformanceReviewCycle as Cycle,
    PerformanceAssignment as Assignment, PerformanceResponse as Response,
    PerformanceGoalSnapshot as Snapshot, PerformanceNotificationDelivery as Delivery,
)
from app.models.base import utcnow, to_utc_naive
from app.services.audit_service import log_event
from app.services.notification_service import create_notification
from app.services.performance_access import (
    PerformanceError, active_employee, assigned_reviewer, own_assignment,
    permitted, require_permission, responses_for, valid_account, visible_assignment,
)
from app.services import performance_validation as validate


def scoped(model, tenant_id, identifier, lock=False):
    try:
        identifier = UUID(str(identifier))
    except (ValueError, TypeError):
        raise PerformanceError('Record not found', 404) from None
    query = model.query.filter_by(tenant_id=tenant_id, id=identifier)
    if lock:
        query = query.populate_existing().with_for_update()
    row = query.first()
    if row is None:
        raise PerformanceError('Record not found', 404)
    return row


def tenant_lock(tenant_id):
    Tenant.query.filter_by(id=tenant_id).with_for_update(key_share=True).one()


def revision(row, value):
    if type(value) is not int or value != row.revision:
        raise PerformanceError('This record changed. Refresh before saving.', 409)


def audit(actor, row, action, **metadata):
    event = log_event('performance.' + action, row.__tablename__, row.id, row.tenant_id, metadata, actor=actor)
    # Legacy audit columns use timestamptz in PostgreSQL: bind an aware UTC value.
    event.created_at = utcnow().replace(tzinfo=timezone.utc)


def iso(value):
    return to_utc_naive(value).isoformat() + 'Z' if value else None


def version_data(version):
    template = scoped(Template, version.tenant_id, version.template_id)
    return dict(id=str(version.id), template_id=str(template.id), title=template.title,
                description=template.description, number=version.number, state=version.state,
                revision=version.revision, questions=version.questions, archived=bool(template.archived_at))


def create_template(actor, tenant, payload):
    require_permission(actor, 'admin')
    template = Template(tenant_id=tenant, title=validate.text(payload.get('title'), 'Title'),
                        description=validate.text(payload.get('description', ''), 'Description', 10000, False))
    db.session.add(template)
    db.session.flush()
    version = Version(tenant_id=tenant, template_id=template.id, number=1,
                      questions=validate.questions(payload.get('questions')))
    db.session.add(version)
    db.session.flush()
    audit(actor, template, 'template_created')
    return version


def version_action(actor, tenant, identifier, action, payload):
    require_permission(actor, 'admin')
    # Parent first serializes concurrent duplicate version numbering.
    initial = scoped(Version, tenant, identifier)
    template = scoped(Template, tenant, initial.template_id, True)
    version = scoped(Version, tenant, identifier, True)
    if action == 'duplicate':
        number = db.session.query(func.max(Version.number)).filter_by(template_id=template.id).scalar() + 1
        copy = Version(tenant_id=tenant, template_id=template.id, number=number, questions=version.questions)
        db.session.add(copy)
        db.session.flush()
        return copy
    if action == 'archive':
        template.archived_at = utcnow()
        audit(actor, template, 'template_archived')
        return version
    if version.state != 'draft' or template.archived_at:
        raise PerformanceError('Published or archived template cannot be edited', 409)
    revision(version, payload.get('revision'))
    if action == 'save':
        version.questions = validate.questions(payload.get('questions'))
        version.revision += 1
        version.preview_digest = None
    elif action == 'preview':
        version.questions = validate.questions(version.questions)
        version.preview_digest = validate.digest(version.questions)
    elif action == 'publish':
        if not version.preview_digest or version.preview_digest != validate.digest(version.questions):
            raise PerformanceError('Preview this version before publishing', 409)
        version.state, version.published_at = 'published', utcnow()
        audit(actor, version, 'template_published')
    else:
        raise PerformanceError('Unknown action', 404)
    return version


def create_cycle(actor, tenant, payload):
    require_permission(actor, 'admin')
    version = scoped(Version, tenant, payload.get('version_id'))
    if version.state != 'published' or scoped(Template, tenant, version.template_id).archived_at:
        raise PerformanceError('Choose an available published template')
    employee_ids = payload.get('employee_ids', [])
    if not isinstance(employee_ids, list) or len(employee_ids) > 500:
        raise PerformanceError('Select up to 500 employees per cycle')
    query = Employee.query.filter_by(tenant_id=tenant, deleted_at=None).filter(Employee.employment_status.in_(['active', 'probation']))
    if payload.get('department_id'):
        try:
            department_id = UUID(str(payload['department_id']))
        except ValueError:
            raise PerformanceError('Invalid department') from None
        query = query.filter_by(department_id=department_id)
    if payload.get('location'):
        query = query.filter_by(work_location=validate.text(payload['location'], 'Location'))
    if employee_ids:
        try:
            selected = {UUID(str(i)) for i in employee_ids}
        except ValueError:
            raise PerformanceError('Invalid employee selection') from None
        query = query.filter(Employee.id.in_(selected))
    elif not payload.get('department_id') and not payload.get('location'):
        raise PerformanceError('Select employees, department or location')
    employees = query.limit(501).all()
    if not employees or len(employees) > 500 or (employee_ids and len(employees) != len(selected)):
        raise PerformanceError('Selection must contain 1–500 eligible employees in this tenant')
    goals = payload.get('goal_ids', [])
    if not isinstance(goals, list) or len(goals) > 100:
        raise PerformanceError('Select at most 100 goals')
    goals = [str(scoped(Goal, tenant, i).id) for i in goals]
    cycle = Cycle(tenant_id=tenant, version_id=version.id, population=sorted(str(e.id) for e in employees),
                  goal_ids=sorted(set(goals)), **validate.cycle_fields(payload))
    db.session.add(cycle)
    db.session.flush()
    audit(actor, cycle, 'cycle_created')
    return cycle


def cycle_data(cycle):
    return dict(id=str(cycle.id), name=cycle.name, version_id=str(cycle.version_id), state=cycle.state,
                revision=cycle.revision, period_start=str(cycle.period_start), period_end=str(cycle.period_end),
                opens_at=iso(cycle.opens_at), employee_deadline=iso(cycle.employee_deadline),
                manager_deadline=iso(cycle.manager_deadline), timezone=cycle.timezone,
                late_policy=cycle.late_policy, feedback_policy=cycle.feedback_policy,
                reminder_offsets=cycle.reminder_offsets, reminders_enabled=cycle.reminders_enabled,
                automated_reminders_available=False, population=cycle.population, goal_ids=cycle.goal_ids)


def eligible(tenant, employee_id):
    employee = active_employee(tenant, employee_id)
    if not employee or not permitted(valid_account(tenant, employee.user_id), 'self'):
        raise PerformanceError('Every employee must have an active linked account')
    manager = active_employee(tenant, employee.manager_id) if employee.manager_id else None
    user = valid_account(tenant, manager.user_id) if manager else None
    if not manager or employee.id == manager.id or not permitted(user, 'review'):
        raise PerformanceError('Every employee needs an active, authorized linked line manager')
    return employee, manager


def cycle_action(actor, tenant, identifier, action, payload):
    require_permission(actor, 'admin')
    tenant_lock(tenant)
    cycle = scoped(Cycle, tenant, identifier, True)
    revision(cycle, payload.get('revision'))
    if action in {'preview', 'publish'}:
        if cycle.state != 'draft':
            raise PerformanceError('Cycle is already activated', 409)
        people = [eligible(tenant, i) for i in cycle.population]
        preview = validate.digest(dict(cycle=cycle_data(cycle), reviewers=[str(m.id) for _, m in people]))
        if action == 'preview':
            cycle.preview_digest = preview
            return cycle
        if cycle.preview_digest != preview:
            raise PerformanceError('Preview the current population and settings before publishing', 409)
        for employee, manager in people:
            assignment = Assignment(tenant_id=tenant, cycle_id=cycle.id, employee_id=employee.id,
                subject_user_id=employee.user_id, reviewer_employee_id=manager.id, reviewer_user_id=manager.user_id,
                employee_snapshot=dict(name=employee.full_name, employee_number=employee.employee_number,
                                       job_title=employee.job_title, department_id=str(employee.department_id) if employee.department_id else None,
                                       location=employee.work_location))
            db.session.add(assignment)
            db.session.flush()
            for goal_id in cycle.goal_ids:
                goal = scoped(Goal, tenant, goal_id)
                applicable = goal.owner_type == 'organization' or (goal.owner_type == 'employee' and goal.employee_id == employee.id) or (goal.owner_type == 'department' and goal.department_id == employee.department_id)
                if applicable:
                    definition = goal.to_dict()
                    # Exclude operational history/actor fields from frozen review target.
                    definition = {key: definition.get(key) for key in ('title', 'description', 'target_value', 'current_value', 'unit', 'start_date', 'due_date', 'weight', 'measurement_type', 'direction', 'baseline', 'measurement_method')}
                    db.session.add(Snapshot(tenant_id=tenant, assignment_id=assignment.id, goal_id=goal.id, definition=definition))
            schedule_notifications(assignment, cycle)
            if utcnow() >= cycle.opens_at:
                notify(assignment, 'employee', 'assigned', utcnow())
            else:
                db.session.add(Delivery(tenant_id=tenant, assignment_id=assignment.id, event_key=f'{assignment.id}:{assignment.round}:{assignment.reviewer_revision}:assigned', recipient_id=assignment.subject_user_id, stage='employee', due_at=cycle.opens_at, next_attempt_at=cycle.opens_at))
        cycle.state = 'published'
    elif action == 'extend':
        if cycle.state != 'published':
            raise PerformanceError('Only active cycles can be extended', 409)
        reason = validate.text(payload.get('reason'), 'Reason', 1000)
        employee, manager = validate.timestamp(payload.get('employee_deadline')), validate.timestamp(payload.get('manager_deadline'))
        if employee < cycle.employee_deadline or manager < cycle.manager_deadline or employee > manager:
            raise PerformanceError('Extensions cannot shorten a deadline')
        cycle.employee_deadline, cycle.manager_deadline = employee, manager
        cycle.deadline_revision += 1
        for assignment in Assignment.query.filter_by(tenant_id=tenant, cycle_id=cycle.id).order_by(Assignment.id).with_for_update():
            cancel_pending(assignment, preserve_assignment_notice=True)
            schedule_notifications(assignment, cycle)
        audit(actor, cycle, 'deadlines_extended', reason=reason)
    elif action in {'close', 'cancel'}:
        cycle.state = 'closed' if action == 'close' else 'cancelled'
        validate.text(payload.get('reason'), 'Reason', 1000)
        for assignment in Assignment.query.filter_by(tenant_id=tenant, cycle_id=cycle.id).order_by(Assignment.id).with_for_update():
            cancel_pending(assignment)
    else:
        raise PerformanceError('Unknown action', 404)
    cycle.revision += 1
    audit(actor, cycle, 'cycle_' + action)
    return cycle


def cancel_pending(assignment, *, preserve_assignment_notice=False):
    pending = Delivery.query.filter_by(tenant_id=assignment.tenant_id, assignment_id=assignment.id, state='pending')
    if preserve_assignment_notice:
        pending = pending.filter(~Delivery.event_key.endswith(':assigned'))
    pending.update({'state': 'cancelled'})


def current_responses(assignment):
    return {r.stage: r for r in Response.query.filter_by(
        tenant_id=assignment.tenant_id, assignment_id=assignment.id, round=assignment.round)}


def stage_pending(assignment, stage):
    response = current_responses(assignment).get(stage)
    return assignment.state not in {'completed', 'cancelled'} and (not response or response.state != 'submitted')


def refresh_completion(assignment):
    responses = current_responses(assignment)
    submitted = {stage for stage, response in responses.items() if response.state == 'submitted'}
    if submitted == {'employee', 'manager'}:
        assignment.state = 'completed'
    elif 'employee' in submitted:
        assignment.state = 'manager_in_progress' if 'manager' in responses else 'awaiting_manager'
    else:
        # Retain legacy state values; stage-specific availability comes from responses.
        assignment.state = 'employee_in_progress' if responses else 'not_started'


def notify_reviewers(assignment, now):
    # The assignment row lock serializes completion/retries; the delivery unique
    # constraint additionally enforces one durable notification per recipient/round.
    for user in User.query.filter_by(tenant_id=assignment.tenant_id, is_active=True, deleted_at=None):
        if not (permitted(user, 'admin') or permitted(user, 'read_all')):
            continue
        key = f'{assignment.id}:{assignment.round}:ready_for_hr:{user.id}'
        if Delivery.query.filter_by(tenant_id=assignment.tenant_id, event_key=key).first():
            continue
        notification = create_notification(tenant_id=assignment.tenant_id, user_id=user.id,
            title='Assessment ready for HR review',
            body='Both assessments have been submitted. Open the completed comparison.',
            notification_type='performance', action_url=f'/performance?assignment={assignment.id}', email_delivery=False)
        if notification is None:
            raise PerformanceError('Unable to create review notification', 503)
        db.session.flush()
        db.session.add(Delivery(tenant_id=assignment.tenant_id, assignment_id=assignment.id,
            event_key=key, recipient_id=user.id, stage='manager', due_at=now,
            next_attempt_at=now, state='sent', attempts=1, notification_id=notification.id))


def schedule_notifications(assignment, cycle):
    if assignment.state in {'completed', 'cancelled'}:
        return
    for stage in ('employee', 'manager'):
        if not stage_pending(assignment, stage):
            continue
        deadline = cycle.employee_deadline if stage == 'employee' else cycle.manager_deadline
        recipient = assignment.subject_user_id if stage == 'employee' else assignment.reviewer_user_id
        offsets = cycle.reminder_offsets if cycle.reminders_enabled else []
        for offset in offsets:
            key = f'{assignment.id}:{assignment.round}:{stage}:{cycle.deadline_revision}:{assignment.reviewer_revision}:{offset}'
            if not Delivery.query.filter_by(tenant_id=assignment.tenant_id, event_key=key).first():
                due = max(cycle.opens_at, deadline - timedelta(days=offset))
                db.session.add(Delivery(tenant_id=assignment.tenant_id, assignment_id=assignment.id, event_key=key,
                    recipient_id=recipient, stage=stage, due_at=due, next_attempt_at=due))


def notify(assignment, stage, event, now):
    key = f'{assignment.id}:{assignment.round}:{assignment.reviewer_revision}:{event}'
    if Delivery.query.filter_by(tenant_id=assignment.tenant_id, event_key=key).first():
        return
    recipient = assignment.subject_user_id if stage == 'employee' else assignment.reviewer_user_id
    user = valid_account(assignment.tenant_id, recipient)
    if not user or not (own_assignment(user, assignment) if stage == 'employee' else assigned_reviewer(user, assignment)):
        return
    notification = create_notification(tenant_id=assignment.tenant_id, user_id=recipient,
        title='Performance assessment update', body='Your assessment has an update. Open Performance to review it.',
        notification_type='performance', action_url=f'/performance?assignment={assignment.id}', email_delivery=False)
    if notification is None:
        return
    db.session.flush()
    db.session.add(Delivery(tenant_id=assignment.tenant_id, assignment_id=assignment.id, event_key=key,
        recipient_id=recipient, stage=stage, due_at=now, next_attempt_at=now, state='sent', attempts=1,
        notification_id=notification.id))


def locked_assignment(tenant, identifier, reviewer=False):
    if reviewer:
        tenant_lock(tenant)
    initial = scoped(Assignment, tenant, identifier)
    cycle = Cycle.query.filter_by(tenant_id=tenant, id=initial.cycle_id).populate_existing().with_for_update(read=True).one()
    assignment = scoped(Assignment, tenant, identifier, True)
    return assignment, cycle


def save_response(actor, tenant, identifier, stage, payload, submit=False, now=None):
    now = now or utcnow()
    if stage not in {'employee', 'manager'}:
        raise PerformanceError('Unknown stage', 404)
    assignment, cycle = locked_assignment(tenant, identifier, reviewer=stage == 'manager')
    authorized = own_assignment(actor, assignment) if stage == 'employee' else assigned_reviewer(actor, assignment)
    if not authorized:
        raise PerformanceError('Record not found', 404)
    version = scoped(Version, tenant, cycle.version_id)
    values = validate.answers(version.questions, stage, payload.get('answers', {}), submit)
    outcomes = payload.get('goal_outcomes', {})
    validate.bounded(outcomes)
    goal_definitions = {str(g.id): g.definition for g in Snapshot.query.filter_by(tenant_id=tenant, assignment_id=assignment.id)}
    allowed_goals = set(goal_definitions)
    if not isinstance(outcomes, dict) or set(outcomes) - allowed_goals:
        raise PerformanceError('Invalid goal outcome reference')
    for goal_id, value in outcomes.items():
        if not isinstance(value, dict) or set(value) - {'actual', 'commentary', 'rating'}:
            raise PerformanceError('Invalid goal outcome')
        if goal_definitions[goal_id].get('measurement_type') == 'qualitative' and value.get('actual') is not None:
            raise PerformanceError('Qualitative outcomes must use commentary, not numeric actuals')
        if value.get('actual') is not None and not validate.number(value['actual']):
            raise PerformanceError('Actual must be a finite number')
        validate.text(value.get('commentary', ''), 'Commentary', 10000, False)
        if value.get('rating') is not None and not validate.number(value['rating']):
            raise PerformanceError('Rating must be numeric')
    response = Response.query.filter_by(tenant_id=tenant, assignment_id=assignment.id, round=assignment.round, stage=stage).first()
    if response and response.state == 'submitted':
        if submit and response.answers == values and response.goal_outcomes == outcomes:
            return assignment
        raise PerformanceError('Submitted answers are immutable', 409)
    if cycle.state != 'published' or now < cycle.opens_at or assignment.state in {'completed', 'cancelled'}:
        raise PerformanceError('Assessment is not open for responses', 409)
    due = cycle.employee_deadline if stage == 'employee' else cycle.manager_deadline
    if cycle.late_policy == 'block' and now > due:
        raise PerformanceError('Submission deadline has passed', 409)
    revision(assignment, payload.get('revision'))
    if response is None:
        response = Response(tenant_id=tenant, assignment_id=assignment.id, round=assignment.round, stage=stage,
            actor_user_id=actor.id, actor_employee_id=assignment.employee_id if stage == 'employee' else assignment.reviewer_employee_id)
        db.session.add(response)
    response.answers, response.goal_outcomes = values, outcomes
    response.revision = (response.revision or 0) + 1
    response.state = 'submitted' if submit else 'draft'
    response.submitted_at = now if submit else None
    db.session.flush()
    refresh_completion(assignment)
    assignment.revision += 1
    if submit:
        Delivery.query.filter_by(tenant_id=tenant, assignment_id=assignment.id, stage=stage, state='pending').update({'state': 'cancelled'})
        schedule_notifications(assignment, cycle)
        notify(assignment, 'manager' if stage == 'employee' else 'employee', stage + '_submitted', now)
        if assignment.state == 'completed':
            notify_reviewers(assignment, now)
        audit(actor, assignment, stage + '_submitted', round=assignment.round)
    db.session.flush()
    return assignment


def detail(actor, tenant, identifier):
    assignment = scoped(Assignment, tenant, identifier)
    if not visible_assignment(actor, assignment):
        raise PerformanceError('Record not found', 404)
    cycle = scoped(Cycle, tenant, assignment.cycle_id)
    if cycle.state == 'draft' or (utcnow() < cycle.opens_at and not permitted(actor, 'admin') and not permitted(actor, 'read_all')):
        raise PerformanceError('Record not found', 404)
    version = scoped(Version, tenant, cycle.version_id)
    responses = [dict(id=str(r.id), round=r.round, stage=r.stage, state=r.state, answers=r.answers,
                      goal_outcomes=r.goal_outcomes, submitted_at=iso(r.submitted_at), actor_user_id=str(r.actor_user_id))
                 for r in responses_for(actor, assignment, cycle)]
    own, reviewer = own_assignment(actor, assignment), assigned_reviewer(actor, assignment)
    stage = 'employee' if assignment.state in {'not_started', 'employee_in_progress'} else 'manager'
    deadline = cycle.employee_deadline if stage == 'employee' else cycle.manager_deadline
    return dict(id=str(assignment.id), employee_id=str(assignment.employee_id), employee=assignment.employee_snapshot,
        reviewer_employee_id=str(assignment.reviewer_employee_id), state=assignment.state, round=assignment.round,
        revision=assignment.revision, cycle=cycle_data(cycle), questions=version.questions, responses=responses,
        ready_for_hr_review=assignment.state == 'completed',
        can_self=own and stage_pending(assignment, 'employee') and cycle.state == 'published' and (cycle.late_policy == 'allow' or utcnow() <= cycle.employee_deadline),
        can_review=reviewer and stage_pending(assignment, 'manager') and cycle.state == 'published' and (cycle.late_policy == 'allow' or utcnow() <= cycle.manager_deadline),
        overdue=assignment.state not in {'completed', 'cancelled'} and utcnow() > deadline,
        goals=[dict(id=str(g.id), **g.definition) for g in Snapshot.query.filter_by(tenant_id=tenant, assignment_id=assignment.id)],
        history=[dict(action=e.action, created_at=iso(e.created_at), metadata=e.metadata_json) for e in AuditLog.query.filter_by(tenant_id=tenant, entity_id=assignment.id).order_by(AuditLog.created_at).limit(100)])


def assignment_action(actor, tenant, identifier, action, payload):
    require_permission(actor, 'reassign' if action == 'reassign' else 'reopen' if action == 'reopen' else 'admin')
    assignment, cycle = locked_assignment(tenant, identifier, reviewer=True)
    revision(assignment, payload.get('revision'))
    reason = validate.text(payload.get('reason'), 'Reason', 1000)
    if action == 'cancel':
        assignment.state = 'cancelled'
    elif action == 'reopen':
        if assignment.state != 'completed' or cycle.state != 'published':
            raise PerformanceError('Only completed assessments in open cycles can be reopened', 409)
        assignment.round += 1
        assignment.state = 'not_started'
    elif action == 'reassign':
        if assignment.state in {'completed', 'cancelled'}:
            raise PerformanceError('Historical reviewer cannot be reassigned', 409)
        manager = scoped(Employee, tenant, payload.get('reviewer_employee_id'))
        employee = active_employee(tenant, assignment.employee_id)
        user = valid_account(tenant, manager.user_id)
        if not employee or not active_employee(tenant, manager.id) or employee.id == manager.id or not permitted(user, 'review'):
            raise PerformanceError('Reviewer must be an active authorized employee')
        delegated = employee.manager_id != manager.id
        if delegated and payload.get('delegate') is not True:
            raise PerformanceError('Explicit delegation is required for a non-line-manager reviewer')
        # Preserve old drafts in their existing round; copy only the submitted self response.
        old_self = Response.query.filter_by(tenant_id=tenant, assignment_id=assignment.id, round=assignment.round, stage='employee', state='submitted').first()
        old_manager = Response.query.filter_by(tenant_id=tenant, assignment_id=assignment.id, round=assignment.round, stage='manager').first()
        if old_manager:
            if old_manager.state != 'submitted':
                old_manager.state = 'superseded'
            assignment.round += 1
            if old_self:
                db.session.add(Response(tenant_id=tenant, assignment_id=assignment.id, round=assignment.round, stage='employee',
                    state='submitted', actor_user_id=old_self.actor_user_id, actor_employee_id=old_self.actor_employee_id,
                    answers=old_self.answers, goal_outcomes=old_self.goal_outcomes, submitted_at=old_self.submitted_at))
        assignment.reviewer_employee_id, assignment.reviewer_user_id = manager.id, manager.user_id
        assignment.delegated = delegated
        assignment.reviewer_revision += 1
        db.session.flush()
        refresh_completion(assignment)
    else:
        raise PerformanceError('Unknown action', 404)
    assignment.revision += 1
    cancel_pending(assignment, preserve_assignment_notice=action == 'reassign')
    schedule_notifications(assignment, cycle)
    if action == 'reassign' and assignment.state == 'awaiting_manager':
        notify(assignment, 'manager', 'reassigned', utcnow())
    audit(actor, assignment, action, reason=reason, round=assignment.round, reviewer=str(assignment.reviewer_employee_id))
    return assignment
