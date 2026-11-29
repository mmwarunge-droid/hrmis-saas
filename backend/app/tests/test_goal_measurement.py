from decimal import Decimal
import pytest
from app.services.goal_measurement import calculate
from app.extensions import db
from app.models import Goal
from app.services.goal_service import create_goal, add_check_in


@pytest.mark.parametrize('actual,target,kind,direction,baseline,expected', [
    (4,10,'quantitative','higher',None,40),
    (5,0,'quantitative','lower',10,50),
    (8,10,'quantitative','higher',5,60),
    (None,None,'qualitative','higher',None,None),
    (15,10,'quantitative','higher',None,100),
])
def test_measurement(actual,target,kind,direction,baseline,expected):
    assert calculate(actual,target,kind,direction,baseline) == expected


def test_lower_requires_explicit_baseline():
    with pytest.raises(ValueError, match='baseline'):
        calculate(2,0,'quantitative','lower')


def test_qualitative_round_trip_and_legacy_values(app, tenant, admin_user):
    from datetime import date, timedelta
    actor = db.session.merge(admin_user)
    goal = create_goal(dict(title='Qualitative development', owner_type='organization',
        measurement_type='qualitative', target_value=None, current_value=None, unit='outcome',
        start_date=date.today(), due_date=date.today()+timedelta(days=30)), tenant.id, actor)
    db.session.refresh(goal)
    assert goal.to_dict()['progress_percent'] is None
    assert goal.to_dict()['current_value'] is None
    check = add_check_in(goal, dict(current_value=None, note='Delivered a mentoring session'), actor)
    assert check.to_dict()['progress_percent'] is None
    assert db.session.get(Goal, goal.id).status == 'active'
    legacy = create_goal(dict(title='Legacy calculation', owner_type='organization',
        target_value=Decimal('10'), current_value=Decimal('4'), unit='items',
        start_date=date.today(), due_date=date.today()+timedelta(days=30)), tenant.id, actor)
    assert legacy.progress_percent == 40
