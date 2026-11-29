"""Explicit measurement semantics; legacy higher-is-better stays unchanged."""
from decimal import Decimal


def calculate(current, target, measurement_type='quantitative', direction='higher', baseline=None):
    if measurement_type == 'qualitative':
        if target is not None or current is not None:
            raise ValueError('Qualitative goals have no numeric target or actual')
        return None
    if measurement_type != 'quantitative' or direction not in {'higher', 'lower'}:
        raise ValueError('Invalid measurement type or direction')
    if current is None or target is None:
        raise ValueError('Quantitative goals require a target and actual')
    current, target = Decimal(str(current)), Decimal(str(target))
    base = Decimal(str(baseline)) if baseline is not None else Decimal('0')
    if not all(v.is_finite() for v in (current, target, base)):
        raise ValueError('Measurement values must be finite')
    if direction == 'lower':
        if baseline is None or base <= target:
            raise ValueError('Lower-is-better requires a baseline greater than target')
        result = (base-current)/(base-target)*100
    else:
        if target <= base:
            raise ValueError('Higher-is-better requires target greater than baseline')
        result = (current-base)/(target-base)*100
    return max(Decimal('0'), min(Decimal('100'), result))


def goal_progress(goal):
    return calculate(goal.current_value, goal.target_value, goal.measurement_type or 'quantitative', goal.direction or 'higher', goal.baseline)
