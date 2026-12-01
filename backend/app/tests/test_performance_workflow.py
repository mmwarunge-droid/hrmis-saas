from datetime import timedelta

import pytest

from app.extensions import db
from app.models import Notification, PerformanceResponse, Tenant
from app.models.base import utcnow
from app.services import performance_service as service
from app.services.performance_access import PerformanceError
from app.tests.test_performance_foundation import review as review_fixture


@pytest.fixture()
def review(app, tenant):
    yield from review_fixture.__wrapped__(app, tenant)


def definition():
    return [
        dict(id='achievement', section='employee', type='short_text', label='Achievement', required=True),
        dict(id='feedback', section='manager', type='long_text', label='Feedback', required=True),
        dict(id='choice', section='employee', type='single_choice', label='Choice', options=['A', 'B']),
        dict(id='choices', section='employee', type='multiple_choice', label='Choices', options=['A', 'B']),
        dict(id='rating', section='manager', type='rating', label='Rating', min=1, max=5),
        dict(id='yes', section='employee', type='yes_no', label='Yes?'),
        dict(id='number', section='employee', type='numeric', label='Number', min=0, max=100),
    ]


def activate(review, opening=None):
    users, employees, _, _ = review
    actor = users['CLIENT_ADMIN']
    tenant = actor.tenant_id
    version = service.create_template(actor, tenant, dict(title='Quarterly assessment', questions=definition()))
    service.version_action(actor, tenant, version.id, 'preview', dict(revision=1))
    service.version_action(actor, tenant, version.id, 'publish', dict(revision=1))
    now = utcnow()
    cycle = service.create_cycle(actor, tenant, dict(version_id=str(version.id), name='Quarter',
        employee_ids=[str(employees['EMPLOYEE'].id)], period_start='2025-01-01', period_end='2025-03-31',
        opens_at=service.iso(opening or now-timedelta(days=1)), employee_deadline=service.iso(now+timedelta(days=1)),
        manager_deadline=service.iso(now+timedelta(days=2)), reminder_offsets=[1, 0, -1], reminders_enabled=True))
    service.cycle_action(actor, tenant, cycle.id, 'preview', dict(revision=1))
    service.cycle_action(actor, tenant, cycle.id, 'publish', dict(revision=1))
    db.session.commit()
    assignment = service.Assignment.query.filter_by(cycle_id=cycle.id).one()
    return users, assignment, cycle, version


def test_seven_question_workflow_private_drafts_receipts_and_hr(review):
    users, assignment, cycle, version = activate(review)
    tenant = cycle.tenant_id
    employee = users['EMPLOYEE']
    values = dict(achievement='Shipped a project', choice='A', choices=['A','B'], yes=False, number=0)
    service.save_response(employee, tenant, assignment.id, 'employee', dict(revision=1, answers=values))
    db.session.commit()
    assert service.detail(users['HR_CONSULTANT'], tenant, assignment.id)['responses'] == []
    assert service.detail(users['MANAGER'], tenant, assignment.id)['responses'] == []
    service.save_response(employee, tenant, assignment.id, 'employee', dict(revision=2, answers=values), True)
    db.session.commit()
    assert assignment.state == 'awaiting_manager'
    count = Notification.query.count()
    service.save_response(employee, tenant, assignment.id, 'employee', dict(revision=2, answers=values), True)
    assert Notification.query.count() == count
    with pytest.raises(PerformanceError, match='immutable'):
        service.save_response(employee, tenant, assignment.id, 'employee', dict(revision=3, answers={'achievement':'changed'}), True)
    manager_values = dict(feedback='Strong delivery', rating=4)
    service.save_response(users['MANAGER'], tenant, assignment.id, 'manager', dict(revision=3, answers=manager_values), True)
    db.session.commit()
    completed = service.detail(users['HR_CONSULTANT'], tenant, assignment.id)
    assert completed['state'] == 'completed' and len(completed['responses']) == 2
    assert completed['responses'][0]['answers'] == values
    with pytest.raises(PerformanceError):
        service.version_action(users['CLIENT_ADMIN'], tenant, version.id, 'save', dict(revision=1, questions=definition()))
    service.assignment_action(users['CLIENT_ADMIN'], tenant, assignment.id, 'reopen', dict(revision=4, reason='Second review round'))
    db.session.commit()
    assert assignment.round == 2
    assert PerformanceResponse.query.filter_by(assignment_id=assignment.id, state='submitted').count() == 2


def test_required_answers_wrong_stage_and_stale_save(review):
    users, a, cycle, _ = activate(review)
    with pytest.raises(PerformanceError, match='required'):
        service.save_response(users['EMPLOYEE'], cycle.tenant_id, a.id, 'employee', dict(revision=1, answers={}), True)
    with pytest.raises(PerformanceError, match='wrong response section'):
        service.save_response(users['EMPLOYEE'], cycle.tenant_id, a.id, 'employee', dict(revision=1, answers={'feedback':'x'}))
    service.save_response(users['EMPLOYEE'], cycle.tenant_id, a.id, 'employee', dict(revision=1, answers={'achievement':'x'}))
    with pytest.raises(PerformanceError, match='Refresh'):
        service.save_response(users['EMPLOYEE'], cycle.tenant_id, a.id, 'employee', dict(revision=1, answers={'achievement':'y'}))


def test_cross_tenant_lookup_and_deadline_block(review):
    users, a, cycle, _ = activate(review)
    other = Tenant(name='Outside', slug='outside')
    db.session.add(other)
    db.session.flush()
    with pytest.raises(PerformanceError) as denied:
        service.detail(users['CLIENT_ADMIN'], other.id, a.id)
    assert denied.value.status == 404
    cycle.late_policy = 'block'
    with pytest.raises(PerformanceError, match='deadline'):
        service.save_response(users['EMPLOYEE'], cycle.tenant_id, a.id, 'employee', dict(revision=1, answers={'achievement':'x'}), True, now=cycle.employee_deadline+timedelta(seconds=1))
    assert a.state == 'not_started'


def test_authenticated_http_rejects_unrelated_employee_and_hr_writes(review, client):
    users, a, cycle, _ = activate(review)
    response = client.post('/api/auth/login', json={'email':users['HR_CONSULTANT'].email, 'password':'StrongPass123!'})
    assert response.status_code == 200
    headers = {'X-CSRF-TOKEN':client.get_cookie('csrf_access_token').value}
    assert client.get(f'/api/performance/assignments/{a.id}').get_json()['data']['responses'] == []
    response = client.post(f'/api/performance/assignments/{a.id}/employee/submit', headers=headers,
                           json={'revision':1, 'answers':{'achievement':'forged'}})
    assert response.status_code == 404
    response = client.post('/api/performance/templates', headers=headers, json={'title':'Forbidden','questions':definition()})
    assert response.status_code == 403


def test_reminders_idempotent_and_cancel_after_submit(review):
    from app.services.performance_reminders import dispatch_performance_reminders
    users, a, cycle, _ = activate(review)
    first = dispatch_performance_reminders(now=cycle.employee_deadline - timedelta(hours=1))
    assert first['sent'] == 1
    assert dispatch_performance_reminders(now=cycle.employee_deadline - timedelta(hours=1))['sent'] == 0
    service.save_response(users['EMPLOYEE'], cycle.tenant_id, a.id, 'employee', dict(revision=1, answers={'achievement':'Done'}), True)
    db.session.commit()
    assert service.Delivery.query.filter_by(assignment_id=a.id, stage='employee', state='pending').count() == 0


def test_reminder_failure_preserves_retry(review, monkeypatch):
    from app.services import performance_reminders
    _, a, cycle, _ = activate(review)
    original = performance_reminders.create_notification
    def unavailable(**kwargs):
        raise RuntimeError('Synthetic delivery failure')
    monkeypatch.setattr(performance_reminders, 'create_notification', unavailable)
    now = cycle.employee_deadline - timedelta(hours=1)
    assert performance_reminders.dispatch_performance_reminders(now=now)['failed'] == 1
    row = service.Delivery.query.filter_by(assignment_id=a.id, state='pending').order_by(service.Delivery.next_attempt_at).first()
    assert row.attempts == 1 and row.failure_code == 'DELIVERY_FAILED'
    monkeypatch.setattr(performance_reminders, 'create_notification', original)
    assert performance_reminders.dispatch_performance_reminders(now=now+timedelta(minutes=3))['sent'] == 1


def test_reassignment_requires_delegation_and_preserves_self_history(review):
    users, a, cycle, _ = activate(review)
    service.save_response(users['EMPLOYEE'], cycle.tenant_id, a.id, 'employee', dict(revision=1, answers={'achievement':'Preserve me'}), True)
    service.save_response(users['MANAGER'], cycle.tenant_id, a.id, 'manager', dict(revision=2, answers={'feedback':'Private draft'}))
    db.session.commit()
    from app.services.auth_service import register_user
    from app.models import Employee
    from datetime import date
    new_user = register_user(dict(tenant_id=cycle.tenant_id, email='delegate@review.test', first_name='New', last_name='Reviewer', password='StrongPass123!', roles=['MANAGER']))
    new_manager = Employee(tenant_id=cycle.tenant_id, user_id=new_user.id, employee_number='NEW', first_name='New', last_name='Reviewer', email='delegate@review.test', hire_date=date(2025,1,1))
    db.session.add(new_manager)
    db.session.commit()
    payload = dict(revision=3, reason='Authorized coverage', reviewer_employee_id=str(new_manager.id))
    with pytest.raises(PerformanceError, match='delegation'):
        service.assignment_action(users['CLIENT_ADMIN'], cycle.tenant_id, a.id, 'reassign', payload)
    service.assignment_action(users['CLIENT_ADMIN'], cycle.tenant_id, a.id, 'reassign', {**payload, 'delegate':True})
    db.session.commit()
    assert a.round == 2
    assert PerformanceResponse.query.filter_by(assignment_id=a.id, round=1, stage='manager').one().answers == {'feedback':'Private draft'}
    view = service.detail(new_user, cycle.tenant_id, a.id)
    assert all(r['stage'] == 'employee' for r in view['responses'])
    with pytest.raises(PerformanceError):
        service.detail(users['MANAGER'], cycle.tenant_id, a.id)


def test_extension_cancels_old_reminders_and_inactive_employee_cannot_submit(review):
    users, a, cycle, _ = activate(review)
    old = [d.id for d in service.Delivery.query.filter_by(assignment_id=a.id, state='pending')]
    service.cycle_action(users['CLIENT_ADMIN'], cycle.tenant_id, cycle.id, 'extend', dict(revision=cycle.revision,
        employee_deadline=service.iso(cycle.employee_deadline+timedelta(days=3)),
        manager_deadline=service.iso(cycle.manager_deadline+timedelta(days=3)), reason='Approved extension'))
    db.session.commit()
    assert all(db.session.get(service.Delivery, i).state == 'cancelled' for i in old)
    from app.models import Employee
    db.session.get(Employee,a.employee_id).employment_status = 'terminated'
    db.session.commit()
    with pytest.raises(PerformanceError) as denied:
        service.save_response(users['EMPLOYEE'], cycle.tenant_id, a.id, 'employee', dict(revision=a.revision, answers={'achievement':'no'}), True)
    assert denied.value.status == 404


def test_bounded_large_cycle_population_and_history_snapshot(review):
    from app.models import Employee, User, Goal, Role, UserRole
    from datetime import date
    users, employees, _, _ = review
    actor = users['CLIENT_ADMIN']
    tenant = actor.tenant_id
    version = service.create_template(actor, tenant, dict(title='Large synthetic cycle', questions=definition()))
    service.version_action(actor, tenant, version.id, 'preview', {'revision':1})
    service.version_action(actor, tenant, version.id, 'publish', {'revision':1})
    people = []
    for n in range(100):
        user = User(tenant_id=tenant, email=f'large{n}@synthetic.test', first_name='Synthetic', last_name=str(n), password_hash=actor.password_hash)
        db.session.add(user)
        db.session.flush()
        db.session.add(UserRole(tenant_id=tenant, user_id=user.id, role_id=Role.query.filter_by(name='EMPLOYEE').one().id))
        person = Employee(tenant_id=tenant, user_id=user.id, employee_number=f'LARGE-{n}', first_name='Synthetic', last_name=str(n), email=user.email, hire_date=date(2025,1,1), manager_id=employees['MANAGER'].id)
        db.session.add(person)
        db.session.flush()
        people.append(str(person.id))
    goal = Goal(tenant_id=tenant, owner_type='organization', title='Frozen target', target_value=10, current_value=0, start_date=date(2025,1,1), due_date=date(2025,12,31))
    db.session.add(goal)
    db.session.flush()
    now = utcnow()
    cycle = service.create_cycle(actor, tenant, dict(version_id=str(version.id), name='Large', employee_ids=people,
        goal_ids=[str(goal.id)], period_start='2025-01-01', period_end='2025-12-31', opens_at=service.iso(now-timedelta(days=1)),
        employee_deadline=service.iso(now+timedelta(days=1)), manager_deadline=service.iso(now+timedelta(days=2))))
    service.cycle_action(actor, tenant, cycle.id, 'preview', {'revision':1})
    service.cycle_action(actor, tenant, cycle.id, 'publish', {'revision':1})
    db.session.commit()
    assert service.Assignment.query.filter_by(cycle_id=cycle.id).count() == 100
    goal.target_value = 20
    db.session.commit()
    assert all(row.definition['target_value'] == 10 for row in service.Snapshot.query.filter_by(goal_id=goal.id))


def test_utc_serializer_handles_legacy_postgres_aware_timestamps():
    from datetime import datetime, timezone
    value = datetime(2026, 11, 27, 21, 0, tzinfo=timezone(timedelta(hours=3)))
    assert service.iso(value) == '2026-11-27T18:00:00Z'


def test_future_opening_notice_and_cli_exit(review, app):
    from app.services.performance_reminders import dispatch_performance_reminders
    opening = utcnow() + timedelta(minutes=10)
    users, assignment, cycle, _ = activate(review, opening=opening)
    cycle.reminders_enabled = False
    db.session.commit()
    with pytest.raises(PerformanceError):
        service.detail(users['EMPLOYEE'], cycle.tenant_id, assignment.id)
    assert dispatch_performance_reminders(now=opening-timedelta(seconds=1))['sent'] == 0
    assert dispatch_performance_reminders(now=opening+timedelta(seconds=1))['sent'] == 1
    assert dispatch_performance_reminders(now=opening+timedelta(seconds=1))['sent'] == 0
    result = app.test_cli_runner().invoke(args=['performance-reminders', '--limit', '10'])
    assert result.exit_code == 0
    assert '"failed": 0' in result.output


def test_extension_preserves_future_assignment_notice_without_reminders(review):
    from app.services.performance_reminders import dispatch_performance_reminders
    opening = utcnow() + timedelta(minutes=10)
    users, assignment, cycle, _ = activate(review, opening=opening)
    cycle.reminders_enabled = False
    service.cycle_action(users['CLIENT_ADMIN'], cycle.tenant_id, cycle.id, 'extend', dict(
        revision=cycle.revision, reason='Approved extension before opening',
        employee_deadline=service.iso(cycle.employee_deadline + timedelta(days=1)),
        manager_deadline=service.iso(cycle.manager_deadline + timedelta(days=1))))
    db.session.commit()
    assert dispatch_performance_reminders(now=opening + timedelta(seconds=1))['sent'] == 1
    assert dispatch_performance_reminders(now=opening + timedelta(seconds=1))['sent'] == 0


def test_reassignment_preserves_future_opening_notice(review):
    from app.services.performance_reminders import dispatch_performance_reminders
    opening = utcnow() + timedelta(minutes=10)
    users, assignment, cycle, _ = activate(review, opening=opening)
    cycle.reminders_enabled = False
    service.assignment_action(users['CLIENT_ADMIN'], cycle.tenant_id, assignment.id, 'reassign', dict(
        revision=assignment.revision, reason='Confirm reviewer before opening',
        reviewer_employee_id=str(assignment.reviewer_employee_id)))
    db.session.commit()
    assert dispatch_performance_reminders(now=opening + timedelta(seconds=1))['sent'] == 1
    assert dispatch_performance_reminders(now=opening + timedelta(seconds=1))['sent'] == 0


def test_employee_and_org_chart_apis_never_serialize_assessment_answers(review, client):
    users, assignment, cycle, _ = activate(review)
    marker = 'PRIVATE-ASSESSMENT-RESPONSE-SENTINEL'
    service.save_response(users['EMPLOYEE'], cycle.tenant_id, assignment.id, 'employee',
        dict(revision=1, answers={'achievement': marker}), True)
    db.session.commit()
    login = client.post('/api/auth/login', json={'email': users['CLIENT_ADMIN'].email, 'password': 'StrongPass123!'})
    assert login.status_code == 200
    for path in ['/api/employees', f'/api/employees/{assignment.employee_id}',
                 '/api/employees/org-chart', '/api/employees/org-chart?format=flat']:
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code)
        serialized = response.get_data(as_text=True)
        assert marker not in serialized
        assert 'goal_outcomes' not in serialized
        assert 'responses' not in serialized


@pytest.mark.parametrize('first', ['employee', 'manager'])
def test_independent_submissions_private_drafts_and_review_notifications(review, first):
    users, a, cycle, _ = activate(review)
    actors = {'employee': users['EMPLOYEE'], 'manager': users['MANAGER']}
    answers = {'employee': {'achievement': 'Private self evidence'}, 'manager': {'feedback': 'Private manager evidence'}}
    second = 'manager' if first == 'employee' else 'employee'
    service.save_response(actors[first], cycle.tenant_id, a.id, first,
                          dict(revision=a.revision, answers=answers[first]))
    db.session.commit()
    for actor in [actors[second], users['CLIENT_ADMIN'], users['HR_CONSULTANT']]:
        assert service.detail(actor, cycle.tenant_id, a.id)['responses'] == []
    service.save_response(actors[first], cycle.tenant_id, a.id, first,
                          dict(revision=a.revision, answers=answers[first]), True)
    db.session.commit()
    assert a.state != 'completed'
    assert Notification.query.filter_by(title='Assessment ready for HR review').count() == 0
    assert service.detail(users['HR_CONSULTANT'], cycle.tenant_id, a.id)['responses'] == []
    if first == 'manager':
        assert service.detail(actors['employee'], cycle.tenant_id, a.id)['responses'] == []
    assert service.detail(actors[second], cycle.tenant_id, a.id)['can_' + ('self' if second == 'employee' else 'review')]
    service.save_response(actors[second], cycle.tenant_id, a.id, second,
                          dict(revision=a.revision, answers=answers[second]), True)
    db.session.commit()
    assert a.state == 'completed'
    for role in ['CLIENT_ADMIN', 'HR_CONSULTANT']:
        detail = service.detail(users[role], cycle.tenant_id, a.id)
        assert detail['ready_for_hr_review'] and len(detail['responses']) == 2
        assert not detail['can_self'] and not detail['can_review']
        assert Notification.query.filter_by(user_id=users[role].id, title='Assessment ready for HR review').count() == 1
    count = Notification.query.count()
    service.save_response(actors[second], cycle.tenant_id, a.id, second,
                          dict(revision=1, answers=answers[second]), True)
    db.session.commit()
    assert Notification.query.count() == count
