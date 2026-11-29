"""Local-only bounded dispatcher. No production scheduler is connected."""
from datetime import timedelta

from app.extensions import db
from app.models import PerformanceNotificationDelivery as Delivery
from app.models.base import utcnow
from app.services import performance_service as service
from app.services.performance_access import own_assignment, assigned_reviewer, valid_account
from app.services.notification_service import create_notification


def dispatch_performance_reminders(*, now=None, limit=100):
    now = now or utcnow()
    if not 1 <= limit <= 500:
        raise ValueError('Limit must be between 1 and 500')
    candidates = [(r.id, r.tenant_id, r.assignment_id) for r in Delivery.query.filter(
        Delivery.state == 'pending', Delivery.next_attempt_at <= now,
    ).order_by(Delivery.next_attempt_at, Delivery.id).limit(limit)]
    db.session.rollback()
    result = dict(sent=0, cancelled=0, failed=0)
    for identifier, tenant, assignment_id in candidates:
        try:
            # Same tenant -> cycle -> assignment -> delivery order as submissions.
            assignment, cycle = service.locked_assignment(tenant, assignment_id, reviewer=True)
            delivery = Delivery.query.filter_by(id=identifier, tenant_id=tenant).populate_existing().with_for_update().one()
            if delivery.state != 'pending' or delivery.next_attempt_at > now:
                db.session.rollback()
                continue
            user = valid_account(tenant, delivery.recipient_id)
            stage_open = assignment.state in (['not_started', 'employee_in_progress'] if delivery.stage == 'employee' else ['awaiting_manager', 'manager_in_progress'])
            authorized = user and (own_assignment(user, assignment) if delivery.stage == 'employee' else assigned_reviewer(user, assignment))
            deadline = cycle.employee_deadline if delivery.stage == 'employee' else cycle.manager_deadline
            assignment_notice = delivery.event_key.endswith(':assigned')
            if not stage_open or not authorized or cycle.state != 'published' or (not cycle.reminders_enabled and not assignment_notice) or (cycle.late_policy == 'block' and now > deadline):
                delivery.state = 'cancelled'
                result['cancelled'] += 1
            elif now < cycle.opens_at:
                delivery.next_attempt_at = cycle.opens_at
            else:
                delivery.attempts += 1
                notification = create_notification(tenant_id=tenant, user_id=delivery.recipient_id,
                    title='Performance assessment due', body='An assessment is awaiting your response. Open Performance for the deadline.',
                    notification_type='performance', action_url=f'/performance?assignment={assignment.id}', email_delivery=False)
                if notification is None:
                    raise RuntimeError('Recipient unavailable')
                db.session.flush()
                delivery.notification_id = notification.id
                delivery.state = 'sent'
                result['sent'] += 1
            db.session.commit()
        except Exception:
            db.session.rollback()
            # Preserve work on failure, without storing sensitive exception text.
            row = Delivery.query.filter_by(id=identifier, state='pending').with_for_update().first()
            if row:
                row.attempts += 1
                row.failure_code = 'DELIVERY_FAILED'
                row.next_attempt_at = now + timedelta(minutes=min(60, 2 ** min(row.attempts, 6)))
                if row.attempts >= 5:
                    row.state = 'failed'
                db.session.commit()
            result['failed'] += 1
    return result
