"""Bounded, plain-data form definitions and stage answers."""
import hashlib
import json
import math
import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.services.performance_access import PerformanceError

TYPES = {'short_text', 'long_text', 'single_choice', 'multiple_choice', 'rating', 'yes_no', 'numeric'}


def text(value, name, maximum=200, required=True):
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise PerformanceError(f'{name} must be text of at most {maximum} characters')
    return value.strip()


def bounded(value):
    try:
        encoded = json.dumps(value, allow_nan=False)
    except (ValueError, TypeError, RecursionError):
        raise PerformanceError('Invalid JSON data') from None
    if len(encoded.encode()) > 131072:
        raise PerformanceError('Assessment data exceeds 128 KiB')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def questions(value):
    bounded(value)
    if not isinstance(value, list) or not 1 <= len(value) <= 100:
        raise PerformanceError('Provide 1–100 questions')
    result, ids = [], set()
    for item in value:
        if not isinstance(item, dict):
            raise PerformanceError('Invalid question')
        key = text(item.get('id'), 'Question identifier', 80)
        if not re.fullmatch(r'[a-zA-Z0-9_-]+', key) or key in ids:
            raise PerformanceError('Question identifiers must be unique letters, numbers, underscores or hyphens')
        ids.add(key)
        kind, section = item.get('type'), item.get('section')
        if kind not in TYPES or section not in {'employee', 'manager'}:
            raise PerformanceError('Invalid question type or section')
        if type(item.get('required', False)) is not bool:
            raise PerformanceError('Required must be a boolean')
        q = dict(id=key, type=kind, section=section, required=item.get('required', False),
                 label=text(item.get('label'), 'Question', 2000),
                 description=text(item.get('description', ''), 'Description', 4000, False))
        if kind in {'single_choice', 'multiple_choice'}:
            options = item.get('options')
            if not isinstance(options, list) or not 2 <= len(options) <= 50:
                raise PerformanceError('Choices require 2–50 options')
            q['options'] = [text(o, 'Option', 200) for o in options]
            if len(set(q['options'])) != len(options):
                raise PerformanceError('Options must be distinct')
        if kind in {'rating', 'numeric'}:
            for field in ('min', 'max'):
                n = item.get(field, 1 if field == 'min' else 5) if kind == 'rating' else item.get(field)
                if n is not None and not number(n):
                    raise PerformanceError('Bounds must be finite numbers')
                q[field] = n
            if q['min'] is not None and q['max'] is not None and q['min'] >= q['max']:
                raise PerformanceError('Maximum must exceed minimum')
            if kind == 'rating':
                if any(type(q[f]) is not int for f in ('min', 'max')) or q['max'] - q['min'] > 20:
                    raise PerformanceError('Rating scale requires integer bounds spanning at most 20')
                q['scale_description'] = text(item.get('scale_description', ''), 'Rating meaning', 2000, False)
        result.append(q)
    if {q['section'] for q in result} != {'employee', 'manager'}:
        raise PerformanceError('Include employee and manager questions')
    return result


def answers(definition, stage, values, submit):
    bounded(values)
    if not isinstance(values, dict):
        raise PerformanceError('Answers must be an object')
    allowed = {q['id']: q for q in definition if q['section'] == stage}
    if set(values) - set(allowed):
        raise PerformanceError('Unknown question or wrong response section')
    for key, q in allowed.items():
        v = values.get(key)
        missing = v is None or v == '' or v == [] or (isinstance(v, str) and not v.strip())
        if missing:
            if submit and q['required']:
                raise PerformanceError(f'Answer required: {q["label"]}')
            continue
        kind = q['type']
        if kind in {'short_text', 'long_text'}:
            text(v, q['label'], 500 if kind == 'short_text' else 10000)
        elif kind == 'yes_no' and type(v) is not bool:
            raise PerformanceError('Yes/no answer must be boolean')
        elif kind == 'single_choice' and v not in q['options']:
            raise PerformanceError('Invalid choice')
        elif kind == 'multiple_choice':
            if not isinstance(v, list) or any(not isinstance(x, str) for x in v) or len(set(v)) != len(v) or set(v) - set(q['options']):
                raise PerformanceError('Invalid multiple choices')
        elif kind in {'rating', 'numeric'}:
            if not number(v) or (kind == 'rating' and type(v) is not int):
                raise PerformanceError('Invalid numeric answer')
            if (q.get('min') is not None and v < q['min']) or (q.get('max') is not None and v > q['max']):
                raise PerformanceError('Answer outside configured range')
    return values


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError()
        return parsed.astimezone(timezone.utc).replace(tzinfo=None)
    except (ValueError, TypeError, AttributeError):
        raise PerformanceError('Timestamp must include an explicit UTC offset') from None


def cycle_fields(payload):
    try:
        start, end = date.fromisoformat(payload['period_start']), date.fromisoformat(payload['period_end'])
        zone = payload.get('timezone', 'UTC')
        ZoneInfo(zone)
    except (ValueError, KeyError, TypeError, ZoneInfoNotFoundError):
        raise PerformanceError('Invalid review period or timezone') from None
    opens = timestamp(payload.get('opens_at'))
    employee = timestamp(payload.get('employee_deadline'))
    manager = timestamp(payload.get('manager_deadline'))
    if start > end or not opens <= employee <= manager:
        raise PerformanceError('Review dates and stage deadlines must be ordered')
    offsets = payload.get('reminder_offsets', [])
    if not isinstance(offsets, list) or len(offsets) > 20 or any(type(x) is not int or not -30 <= x <= 365 for x in offsets) or len(set(offsets)) != len(offsets):
        raise PerformanceError('Reminder offsets must be up to 20 distinct days, from -30 to 365')
    late, feedback = payload.get('late_policy', 'allow'), payload.get('feedback_policy', 'completed')
    if late not in {'allow', 'block'} or feedback not in {'completed', 'hr_only'}:
        raise PerformanceError('Invalid late or feedback policy')
    if type(payload.get('reminders_enabled', False)) is not bool:
        raise PerformanceError('Reminder preference must be boolean')
    return dict(name=text(payload.get('name'), 'Cycle name'), period_start=start, period_end=end,
                opens_at=opens, employee_deadline=employee, manager_deadline=manager, timezone=zone,
                reminder_offsets=offsets, reminders_enabled=payload.get('reminders_enabled', False),
                late_policy=late, feedback_policy=feedback)
