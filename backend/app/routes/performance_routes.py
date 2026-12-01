"""Assessment API: explicit action permission plus object-level policy."""
from functools import wraps
from flask import Blueprint, request
from flask_jwt_extended import current_user, jwt_required
from sqlalchemy import and_, or_, func

from app.extensions import db
from app.models import Employee
from app.services import performance_service as service
from app.services.performance_access import PerformanceError, permitted, require_permission
from app.utils.decorators import active_tenant_id
from app.utils.response import success, fail

performance_bp = Blueprint('performance', __name__, url_prefix='/performance')


def endpoint(fn):
    @wraps(fn)
    @jwt_required()
    def wrapped(*args, **kwargs):
        try:
            result = fn(active_tenant_id(), *args, **kwargs)
            db.session.commit()
            return result
        except PerformanceError as exc:
            db.session.rollback()
            return fail('PERFORMANCE_ERROR', str(exc), exc.status)
    return wrapped


def body():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise PerformanceError('Expected a JSON object')
    service.validate.bounded(payload)
    return payload


def pagination(query):
    try:
        page = max(1, int(request.args.get('page', 1)))
        per_page = min(100, max(1, int(request.args.get('per_page', 20))))
    except ValueError:
        raise PerformanceError('Invalid pagination') from None
    return query.paginate(page=page, per_page=per_page, error_out=False)


def listing(page, serialize):
    return success(dict(items=[serialize(row) for row in page.items], meta=dict(page=page.page, pages=page.pages, total=page.total)))


@performance_bp.route('/templates', methods=['GET', 'POST'])
@endpoint
def templates(tenant):
    require_permission(current_user, 'admin')
    if request.method == 'POST':
        return success(service.version_data(service.create_template(current_user, tenant, body())), status=201)
    query = service.Version.query.filter_by(tenant_id=tenant).order_by(service.Version.created_at.desc())
    return listing(pagination(query), service.version_data)


@performance_bp.post('/templates/<uuid:identifier>/<action>')
@endpoint
def template_action(tenant, identifier, action):
    return success(service.version_data(service.version_action(current_user, tenant, identifier, action, body())))


@performance_bp.route('/cycles', methods=['GET', 'POST'])
@endpoint
def cycles(tenant):
    if request.method == 'POST':
        return success(service.cycle_data(service.create_cycle(current_user, tenant, body())), status=201)
    if not (permitted(current_user, 'admin') or permitted(current_user, 'read_all')):
        raise PerformanceError('Insufficient performance permission', 403)
    query = service.Cycle.query.filter_by(tenant_id=tenant).order_by(service.Cycle.created_at.desc())
    return listing(pagination(query), service.cycle_data)


@performance_bp.post('/cycles/<uuid:identifier>/<action>')
@endpoint
def cycle_action(tenant, identifier, action):
    return success(service.cycle_data(service.cycle_action(current_user, tenant, identifier, action, body())))


def assignments_query(tenant):
    A, C = service.Assignment, service.Cycle
    query = A.query.join(C, and_(C.id == A.cycle_id, C.tenant_id == A.tenant_id)).filter(A.tenant_id == tenant, C.state != 'draft')
    if not (permitted(current_user, 'read_all') or permitted(current_user, 'admin')):
        employee = Employee.query.filter_by(tenant_id=tenant, user_id=current_user.id, deleted_at=None).filter(Employee.employment_status.in_(['active', 'probation'])).first()
        if not employee:
            return query.filter(False)
        allowed = []
        if permitted(current_user, 'self'):
            allowed.append(and_(A.employee_id == employee.id, A.subject_user_id == current_user.id))
        if permitted(current_user, 'review'):
            reports = db.session.query(Employee.id).filter(Employee.tenant_id == tenant, Employee.manager_id == employee.id, Employee.deleted_at.is_(None), Employee.employment_status.in_(['active', 'probation']))
            allowed.append(and_(A.reviewer_employee_id == employee.id, A.reviewer_user_id == current_user.id, or_(A.employee_id.in_(reports), A.delegated.is_(True))))
        query = query.filter(or_(*allowed) if allowed else False, C.opens_at <= service.utcnow())
    for param, column in [('employee_id', A.employee_id), ('cycle_id', A.cycle_id), ('manager_id', A.reviewer_employee_id)]:
        if request.args.get(param):
            try:
                value = service.UUID(request.args[param])
            except ValueError:
                raise PerformanceError('Invalid filter identifier') from None
            query = query.filter(column == value)
    if request.args.get('state'):
        query = query.filter(A.state == request.args['state'])
    if request.args.get('department_id') or request.args.get('location'):
        if request.args.get('department_id'):
            try:
                dept = service.UUID(request.args['department_id'])
            except ValueError:
                raise PerformanceError('Invalid department identifier') from None
            query = query.filter(A.employee_snapshot['department_id'].as_string() == str(dept))
        if request.args.get('location'):
            query = query.filter(A.employee_snapshot['location'].as_string() == request.args['location'])
    pending = {}
    for stage in ('employee', 'manager'):
        submitted = db.session.query(service.Response.id).filter(
            service.Response.tenant_id == A.tenant_id, service.Response.assignment_id == A.id,
            service.Response.round == A.round, service.Response.stage == stage,
            service.Response.state == 'submitted').exists()
        pending[stage] = and_(A.state.notin_(['completed', 'cancelled']), ~submitted)
    if request.args.get('overdue') == 'true':
        query = query.filter(or_(and_(pending['employee'], C.employee_deadline < service.utcnow()),
                                 and_(pending['manager'], C.manager_deadline < service.utcnow())))
    if request.args.get('tasks') == 'true':
        query = query.filter(or_(and_(A.subject_user_id == current_user.id, pending['employee']),
                                 and_(A.reviewer_user_id == current_user.id, pending['manager'])))
    return query


def assignment_summary(row):
    cycle = service.scoped(service.Cycle, row.tenant_id, row.cycle_id)
    return dict(id=str(row.id), employee_id=str(row.employee_id), employee=row.employee_snapshot,
                name=cycle.name, state=row.state, cycle_id=str(cycle.id),
                employee_deadline=service.iso(cycle.employee_deadline), manager_deadline=service.iso(cycle.manager_deadline))


@performance_bp.get('/assignments')
@endpoint
def assignments(tenant):
    return listing(pagination(assignments_query(tenant).order_by(service.Assignment.created_at.desc(), service.Assignment.id)), assignment_summary)


@performance_bp.get('/summary')
@endpoint
def summary(tenant):
    require_permission(current_user, 'read_all')
    counts = dict(assignments_query(tenant).with_entities(service.Assignment.state, func.count(service.Assignment.id)).group_by(service.Assignment.state).all())
    total = sum(counts.values())
    return success(dict(counts=counts, total=total, completion_percent=round(100 * counts.get('completed', 0) / total, 1) if total else 0))


@performance_bp.get('/assignments/<uuid:identifier>')
@endpoint
def assignment_detail(tenant, identifier):
    return success(service.detail(current_user, tenant, identifier))


@performance_bp.post('/assignments/<uuid:identifier>/<stage>/<action>')
@endpoint
def response_save(tenant, identifier, stage, action):
    if action not in {'save', 'submit'}:
        raise PerformanceError('Unknown response action', 404)
    service.save_response(current_user, tenant, identifier, stage, body(), submit=action == 'submit')
    return success(service.detail(current_user, tenant, identifier))


@performance_bp.post('/assignments/<uuid:identifier>/<action>')
@endpoint
def assignment_action(tenant, identifier, action):
    service.assignment_action(current_user, tenant, identifier, action, body())
    return success(service.detail(current_user, tenant, identifier))
