from datetime import datetime
from asuka.actions import due_time


def test_clock_around_midnight():
    now = datetime(2026, 1, 1, 9)
    midnight = datetime(2026, 1, 2)
    assert due_time("half past midnight", now) == midnight.replace(minute=30)
    assert due_time("12 in the morning", now) == midnight
    assert due_time("12 this evening", now) == midnight
    assert due_time("half past noon", now) == now.replace(hour=12, minute=30)
    assert due_time("12", now) == now.replace(hour=12)
    assert due_time("0:30", now) == midnight.replace(minute=30)


def test_named_evening_ends_at_the_following_midnight():
    now = datetime(2026, 1, 1, 9)
    assert due_time("tomorrow at 12 in the evening", now) == datetime(2026, 1, 3)
    assert due_time("friday at 12 this evening", now) == datetime(2026, 1, 3)
    assert due_time("tomorrow at 12 in the morning", now) == datetime(2026, 1, 2)
    assert due_time("friday at 12 pm", now) == datetime(2026, 1, 2, 12)
