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
