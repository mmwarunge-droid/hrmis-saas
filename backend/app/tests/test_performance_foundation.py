from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import Employee, PerformanceAssignment, PerformanceResponse, PerformanceReviewCycle, PerformanceTemplate, PerformanceTemplateVersion
from app.models.base import utcnow
from app.services.auth_service import register_user
from app.services.performance_access import assigned_reviewer, own_assignment, response_visible, visible_assignment


@pytest.fixture()
def review(app, tenant):
    with app.app_context():
        users, employees = {}, {}
        for role in ('EMPLOYEE', 'MANAGER', 'HR_CONSULTANT', 'CLIENT_ADMIN'):
            user = register_user(dict(tenant_id=tenant.id, email=f'{role}@review.test', first_name=role, last_name='Synthetic', password='StrongPass123!', roles=[role]))
            employee = Employee(tenant_id=tenant.id, user_id=user.id, employee_number=role, first_name=role, last_name='Synthetic', email=f'{role}@review.test', hire_date=date(2025, 1, 1))
            db.session.add(employee)
            db.session.flush()
            users[role], employees[role] = user, employee
        employees['EMPLOYEE'].manager_id = employees['MANAGER'].id
        template = PerformanceTemplate(tenant_id=tenant.id, title='Synthetic')
        db.session.add(template)
        db.session.flush()
        version = PerformanceTemplateVersion(tenant_id=tenant.id, template_id=template.id, number=1)
        db.session.add(version)
        db.session.flush()
        now = utcnow()
        cycle = PerformanceReviewCycle(tenant_id=tenant.id, version_id=version.id, name='Quarter', period_start=date(2025, 1, 1), period_end=date(2025, 3, 31), opens_at=now-timedelta(days=1), employee_deadline=now+timedelta(days=1), manager_deadline=now+timedelta(days=3))
        db.session.add(cycle)
        db.session.flush()
        assignment = PerformanceAssignment(tenant_id=tenant.id, cycle_id=cycle.id, employee_id=employees['EMPLOYEE'].id, reviewer_employee_id=employees['MANAGER'].id, subject_user_id=users['EMPLOYEE'].id, reviewer_user_id=users['MANAGER'].id, employee_snapshot={})
        db.session.add(assignment)
        db.session.commit()
        yield users, employees, assignment, cycle


def test_private_drafts_and_completed_visibility(review):
    users, employees, assignment, cycle = review
    response = PerformanceResponse(tenant_id=assignment.tenant_id, assignment_id=assignment.id, round=1, stage='employee', actor_user_id=users['EMPLOYEE'].id, actor_employee_id=employees['EMPLOYEE'].id, state='draft')
    assert own_assignment(users['EMPLOYEE'], assignment)
    assert assigned_reviewer(users['MANAGER'], assignment)
    assert response_visible(users['EMPLOYEE'], assignment, response, cycle)
    for role in ('MANAGER', 'HR_CONSULTANT', 'CLIENT_ADMIN'):
        assert not response_visible(users[role], assignment, response, cycle)
    response.state = 'submitted'
    response.submitted_at = utcnow()
    assert response_visible(users['MANAGER'], assignment, response, cycle)
    assert not response_visible(users['HR_CONSULTANT'], assignment, response, cycle)
    assignment.state = 'completed'
    assert response_visible(users['HR_CONSULTANT'], assignment, response, cycle)


def test_manager_change_revokes_review_access(review):
    users, employees, assignment, _ = review
    employees['EMPLOYEE'].manager_id = employees['CLIENT_ADMIN'].id
    assert not assigned_reviewer(users['MANAGER'], assignment)
    assert not visible_assignment(users['MANAGER'], assignment)


def test_general_read_does_not_grant_assessment_access(review):
    _, _, assignment, _ = review
    other = register_user(dict(tenant_id=assignment.tenant_id, email='other@review.test', first_name='Other', last_name='Employee', password='StrongPass123!', roles=['EMPLOYEE']))
    assert other.has_permissions({'employee:read', 'goal:read'})
    assert not visible_assignment(other, assignment)


def test_default_role_privileges(review):
    users, _, _, _ = review
    assert not users['HR_CONSULTANT'].has_permissions({'performance:admin'})
    assert users['HR_CONSULTANT'].has_permissions({'performance:read_all'})
    assert not users['EMPLOYEE'].has_permissions({'performance:review'})
    assert users['CLIENT_ADMIN'].has_permissions({'performance:reopen', 'performance:reassign'})
