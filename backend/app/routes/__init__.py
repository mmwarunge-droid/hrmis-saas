def register_blueprints(app):
    from app.routes.form_draft_routes import form_draft_bp
    from app.routes.attendance_routes import attendance_bp
    from app.routes.auth_routes import auth_bp
    from app.routes.dashboard_routes import dashboard_bp
    from app.routes.document_routes import document_bp
    from app.routes.employee_routes import employee_bp
    from app.routes.employee_home_routes import employee_home_bp
    from app.routes.leave_routes import leave_bp
    from app.routes.goal_routes import goal_bp
    from app.routes.onboarding_routes import onboarding_bp
    from app.routes.notification_routes import notification_bp
    from app.routes.signature_provider_routes import (
        signature_provider_bp,
    )
    from app.routes.signature_routes import signature_bp
    from app.routes.tenant_routes import tenant_bp
    from app.routes.user_routes import user_bp

    from app.routes.performance_routes import performance_bp

    blueprints = [
        performance_bp,
        form_draft_bp,
        auth_bp,
        tenant_bp,
        user_bp,
        employee_bp,
        employee_home_bp,
        document_bp,
        leave_bp,
        goal_bp,
        attendance_bp,
        onboarding_bp,
        notification_bp,
        signature_bp,
        signature_provider_bp,
        dashboard_bp,
    ]
    api_prefix = app.config['API_PREFIX'].rstrip('/')
    for blueprint in blueprints:
        blueprint_prefix = (blueprint.url_prefix or '').rstrip('/')
        app.register_blueprint(blueprint, url_prefix=f'{api_prefix}{blueprint_prefix}')
