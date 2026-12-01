"""Assignment policy: role grants never substitute for subject/reviewer scope."""
from app.models import Employee, PerformanceResponse, User


class PerformanceError(Exception):
    def __init__(self, message, status=422):
        self.status = status
        super().__init__(message)


def permitted(user, action):
    return user is not None and user.is_active and user.deleted_at is None and user.has_permissions({f'performance:{action}'})


def require_permission(user, action):
    if not permitted(user, action):
        raise PerformanceError('Insufficient performance permission', 403)


def active_employee(tenant_id, employee_id):
    return Employee.query.filter_by(
        tenant_id=tenant_id, id=employee_id, deleted_at=None,
    ).filter(Employee.employment_status.in_(['active', 'probation'])).first()


def valid_account(tenant_id, user_id):
    return User.query.filter_by(id=user_id, tenant_id=tenant_id, is_active=True, deleted_at=None).first()


def own_assignment(user, assignment):
    employee = active_employee(assignment.tenant_id, assignment.employee_id)
    return bool(permitted(user, 'self') and str(user.tenant_id) == str(assignment.tenant_id)
                and employee and employee.user_id == user.id == assignment.subject_user_id)


def assigned_reviewer(user, assignment):
    employee = active_employee(assignment.tenant_id, assignment.employee_id)
    manager = active_employee(assignment.tenant_id, assignment.reviewer_employee_id)
    return bool(permitted(user, 'review') and str(user.tenant_id) == str(assignment.tenant_id)
                and employee and manager and manager.user_id == user.id == assignment.reviewer_user_id
                and (assignment.delegated or employee.manager_id == manager.id))


def visible_assignment(user, assignment):
    if str(user.tenant_id) != str(assignment.tenant_id) and not user.has_role('SUPER_ADMIN'):
        return False
    return (permitted(user, 'read_all') or permitted(user, 'admin')
            or own_assignment(user, assignment) or assigned_reviewer(user, assignment))


def response_visible(user, assignment, response, cycle):
    """Private drafts stay private even from cycle authors and HR readers."""
    if not visible_assignment(user, assignment):
        return False
    if response.state != 'submitted':
        return response.state == 'draft' and response.actor_user_id == user.id and (
            own_assignment(user, assignment) if response.stage == 'employee'
            else assigned_reviewer(user, assignment))
    completed_round = assignment.state == 'completed' and response.round == assignment.round
    if response.round < assignment.round:
        completed_round = PerformanceResponse.query.filter_by(tenant_id=assignment.tenant_id, assignment_id=assignment.id, round=response.round, stage='manager', state='submitted').count() == 1 and PerformanceResponse.query.filter_by(tenant_id=assignment.tenant_id, assignment_id=assignment.id, round=response.round, stage='employee', state='submitted').count() == 1
    if own_assignment(user, assignment):
        return response.stage == 'employee' or (
            completed_round and cycle.feedback_policy == 'completed')
    if assigned_reviewer(user, assignment):
        return (response.stage == 'employee' and response.round == assignment.round) or response.actor_user_id == user.id
    return completed_round and (permitted(user, 'read_all') or permitted(user, 'admin'))


def responses_for(user, assignment, cycle):
    return [r for r in PerformanceResponse.query.filter_by(
        tenant_id=assignment.tenant_id, assignment_id=assignment.id,
    ).order_by(PerformanceResponse.round, PerformanceResponse.stage)
        if response_visible(user, assignment, r, cycle)]
