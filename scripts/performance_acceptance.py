"""Disposable local full-stack fixture/server. Never points at production.

Run from backend with PYTHONPATH=. and a private fixture path supplied by env.
Creates synthetic accounts, not tokens; browser must use real login/MFA.
"""
import json
import os
from pathlib import Path
from datetime import date

from app.config import TestingConfig
from app import create_app
from app.extensions import db
from app.models import Tenant, Employee
from app.models.base import utcnow
from app.services.auth_service import register_user
from app.services.rbac_service import seed_roles_permissions
from app.services.mfa_service import _encrypt_secret
from flask_migrate import upgrade

config = json.loads(Path(os.environ['PERFORMANCE_FIXTURE']).read_text())
TestingConfig.SQLALCHEMY_DATABASE_URI = 'postgresql+psycopg2://ubuntu@127.0.0.1:55439/performance_browser'
TestingConfig.REDIS_URL = 'redis://127.0.0.1:6393/0'
TestingConfig.JWT_SECRET_KEY = config['jwt']
TestingConfig.MFA_REQUIRED_ROLES = ['CLIENT_ADMIN']
TestingConfig.MFA_ENCRYPTION_KEYS = [config['encryption']]
TestingConfig.CORS_ORIGINS = ['http://localhost:5193']
app = create_app('testing')
with app.app_context():
    upgrade(directory='migrations')
    seed_roles_permissions()
    tenant = Tenant.query.filter_by(slug='performance-browser').first()
    if tenant is None:
        tenant = Tenant(name='Synthetic Performance Ltd', slug='performance-browser')
        other = Tenant(name='Other Synthetic Tenant', slug='performance-other')
        db.session.add_all([tenant, other])
        db.session.flush()
        people = {}
        for name, role in [('admin','CLIENT_ADMIN'), ('employee','EMPLOYEE'), ('manager','MANAGER'), ('hr','HR_CONSULTANT'), ('outsider','EMPLOYEE')]:
            tid = other.id if name == 'outsider' else tenant.id
            user = register_user(dict(tenant_id=tid, email=f'{name}@performance.test', first_name=name.title(), last_name='Synthetic', password=config['password'], roles=[role]))
            user.email_verified_at = utcnow()
            if name == 'admin':
                user.mfa_secret_encrypted = _encrypt_secret(config['mfa'])
                user.mfa_enabled_at = utcnow()
            employee = Employee(tenant_id=tid, user_id=user.id, employee_number=f'PERF-{name}', first_name=name.title(), last_name='Synthetic', email=f'{name}@performance.test', hire_date=date(2025,1,1), job_title='Synthetic QA', work_location='Nairobi')
            db.session.add(employee)
            db.session.flush()
            people[name] = employee
        people['employee'].manager_id = people['manager'].id
        db.session.commit()
        config['employees'] = {key:str(value.id) for key,value in people.items()}
        config['tenant'] = str(tenant.id)
        Path(os.environ['PERFORMANCE_FIXTURE']).write_text(json.dumps(config))
app.run(host='127.0.0.1', port=5063, threaded=True, use_reloader=False)
