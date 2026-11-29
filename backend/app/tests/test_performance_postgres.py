"""Opt-in migration gate using an exclusively disposable local database."""
import os
import uuid
from datetime import date
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.engine import make_url


@pytest.mark.skipif(not os.getenv('PERFORMANCE_TEST_DATABASE_URL'), reason='Dedicated PostgreSQL URL required')
def test_migration_populated_upgrade_constraints_and_safe_downgrade():
    from app.config import TestingConfig
    from app import create_app
    from app.extensions import db
    from flask_migrate import upgrade, downgrade
    url = make_url(os.environ['PERFORMANCE_TEST_DATABASE_URL'])
    assert url.host in {'127.0.0.1', 'localhost'} and url.database.startswith('performance_')
    previous = TestingConfig.SQLALCHEMY_DATABASE_URI
    TestingConfig.SQLALCHEMY_DATABASE_URI = url.render_as_string(hide_password=False)
    app = create_app('testing')
    TestingConfig.SQLALCHEMY_DATABASE_URI = previous
    with app.app_context():
        upgrade(revision='036_private_form_drafts')
        from app.models import Tenant, Employee, PerformanceTemplate, PerformanceTemplateVersion
        tenant = Tenant(name='Migration fixture', slug='migration-fixture')
        other = Tenant(name='Other fixture', slug='other-fixture')
        db.session.add_all([tenant, other])
        db.session.flush()
        employee = Employee(tenant_id=tenant.id, employee_number='MIGRATION', first_name='Synthetic', last_name='Employee', email='migration@local.test', hire_date=date(2025, 1, 1))
        db.session.add(employee)
        db.session.flush()
        goal_id = uuid.uuid4()
        db.session.execute(text("INSERT INTO goals (id,tenant_id,employee_id,title,target_value,current_value,progress_percent,start_date,due_date,created_at,updated_at) VALUES (:id,:tenant,:employee,'Preserved KPI',10,4,40,'2025-01-01','2025-12-31',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"), {'id':goal_id,'tenant':tenant.id,'employee':employee.id})
        db.session.commit()
        ids = tenant.id, other.id, employee.id, goal_id
        db.session.execute(text("INSERT INTO goal_check_ins (id,tenant_id,goal_id,current_value,progress_percent,health,note,created_at,updated_at) VALUES (:id,:tenant,:goal,4,40,'on_track','Legacy synthetic check-in',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"), {'id':uuid.uuid4(),'tenant':tenant.id,'goal':goal_id})
        db.session.commit()
        db.session.remove()
        upgrade(revision='037_performance_assessments')
        assert len([t for t in inspect(db.engine).get_table_names() if t.startswith('performance_')]) == 7
        assert db.session.execute(text('SELECT progress_percent FROM goals WHERE id=:id'), {'id':ids[3]}).scalar() == 40
        template = PerformanceTemplate(tenant_id=ids[0], title='Protected history')
        db.session.add(template)
        db.session.commit()
        template_id = template.id
        db.session.add(PerformanceTemplateVersion(tenant_id=ids[1], template_id=template_id, number=1))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        db.session.remove()
        with pytest.raises(SystemExit) as refused:
            downgrade(revision='036_private_form_drafts')
        assert refused.value.code == 1
        assert db.session.execute(text('SELECT version_num FROM alembic_version')).scalar() == '037_performance_assessments'
        db.session.execute(text('DELETE FROM performance_templates'))
        db.session.commit()
        db.session.remove()
        downgrade(revision='036_private_form_drafts')
        assert db.session.execute(text('SELECT current_value FROM goals WHERE id=:id'), {'id':ids[3]}).scalar() == 4
        db.session.remove()
        upgrade(revision='037_performance_assessments')
        assert db.session.execute(text("SELECT count(*) FROM permissions WHERE code LIKE 'performance:%'")).scalar() == 6


@pytest.mark.skipif(not os.getenv('PERFORMANCE_TEST_DATABASE_URL'), reason='Dedicated PostgreSQL URL required')
def test_postgres_concurrent_submission_and_reminder_delivery():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from types import SimpleNamespace
    from app.config import TestingConfig
    from app import create_app
    from app.extensions import db
    from app.models import Tenant, User, Notification, PerformanceResponse
    from app.services.rbac_service import seed_roles_permissions
    from app.tests.test_performance_foundation import review
    from app.tests.test_performance_workflow import activate
    from app.services import performance_service as service
    from app.services.performance_reminders import dispatch_performance_reminders
    url = make_url(os.environ['PERFORMANCE_TEST_DATABASE_URL'])
    assert url.host in {'127.0.0.1', 'localhost'} and url.database.startswith('performance_')
    previous = TestingConfig.SQLALCHEMY_DATABASE_URI
    TestingConfig.SQLALCHEMY_DATABASE_URI = url.render_as_string(hide_password=False)
    app = create_app('testing')
    TestingConfig.SQLALCHEMY_DATABASE_URI = previous
    with app.app_context():
        seed_roles_permissions()
        tenant = Tenant(name='Concurrency fixture', slug='concurrency-fixture')
        db.session.add(tenant)
        db.session.commit()
        fixture = review.__wrapped__(app, SimpleNamespace(id=tenant.id))
        users, assignment, cycle, _ = activate(next(fixture))
        aid, tid, uid = assignment.id, tenant.id, users['EMPLOYEE'].id
        before = Notification.query.filter_by(tenant_id=tid).count()
        deadline = cycle.employee_deadline
        barrier = Barrier(2)
        def submit():
            with app.app_context():
                actor = db.session.get(User, uid)
                barrier.wait(timeout=10)
                row = service.save_response(actor, tid, aid, 'employee', {'revision':1, 'answers':{'achievement':'Concurrent success'}}, True)
                db.session.commit()
                return str(row.id)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(submit) for _ in range(2)]
            assert [f.result(timeout=20) for f in futures] == [str(aid), str(aid)]
        db.session.expire_all()
        assert PerformanceResponse.query.filter_by(assignment_id=aid, stage='employee', state='submitted').count() == 1
        assert Notification.query.filter_by(tenant_id=tid).count() == before + 1
        # Manager reminders are now active; two overlapping dispatchers must deduplicate.
        db.session.rollback()
        def dispatch():
            with app.app_context():
                return dispatch_performance_reminders(now=deadline)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: dispatch(), range(2)))
        assert sum(r['sent'] for r in results) == 1
        fixture.close()


@pytest.mark.skipif(not os.getenv('PERFORMANCE_TEST_DATABASE_URL'), reason='Dedicated PostgreSQL URL required')
def test_measurement_migration_preserves_populated_records_and_rejects_loss():
    from app.config import TestingConfig
    from app import create_app
    from app.extensions import db
    from flask_migrate import upgrade, downgrade
    from app.models import Goal, GoalCheckIn
    url = make_url(os.environ['PERFORMANCE_TEST_DATABASE_URL'])
    assert url.host in {'127.0.0.1', 'localhost'} and url.database.startswith('performance_')
    previous = TestingConfig.SQLALCHEMY_DATABASE_URI
    TestingConfig.SQLALCHEMY_DATABASE_URI = url.render_as_string(hide_password=False)
    app = create_app('testing')
    TestingConfig.SQLALCHEMY_DATABASE_URI = previous
    with app.app_context():
        upgrade(revision='038_goal_measurement')
        goal = Goal.query.filter_by(title='Preserved KPI').one()
        assert goal.target_value == 10 and goal.current_value == 4 and goal.progress_percent == 40
        assert goal.measurement_type == 'quantitative' and goal.direction == 'higher'
        old_check = GoalCheckIn.query.filter_by(goal_id=goal.id).one()
        assert old_check.current_value == 4 and old_check.progress_percent == 40
        assert old_check.note == 'Legacy synthetic check-in'
        gid = goal.id
        db.session.remove()
        downgrade(revision='037_performance_assessments')
        upgrade(revision='038_goal_measurement')
        goal = db.session.get(Goal, gid)
        assert goal.current_value == 4 and goal.progress_percent == 40
        qualitative = Goal(tenant_id=goal.tenant_id, title='Synthetic qualitative', owner_type='organization', measurement_type='qualitative', target_value=None, current_value=None, progress_percent=None, start_date=date(2025,1,1), due_date=date(2025,12,31))
        db.session.add(qualitative)
        db.session.flush()
        db.session.add(GoalCheckIn(tenant_id=goal.tenant_id, goal_id=qualitative.id, current_value=None, progress_percent=None, health='on_track', note='Synthetic preserved commentary'))
        db.session.commit()
        qid = qualitative.id
        db.session.remove()
        with pytest.raises(SystemExit):
            downgrade(revision='037_performance_assessments')
        assert db.session.get(Goal,qid).target_value is None
        assert GoalCheckIn.query.filter_by(goal_id=qid).one().note == 'Synthetic preserved commentary'
