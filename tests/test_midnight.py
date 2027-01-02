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


def test_relative_evening_ends_after_the_requested_day():
    now = datetime(2026, 1, 1, 9)
    assert due_time("in 1 day at 12 in the evening", now) == datetime(2026, 1, 3)
    assert due_time("in 1 day at 12 in the morning", now) == datetime(2026, 1, 2)


def test_tonight_does_not_select_the_previous_evening():
    now = datetime(2026, 1, 1, 0, 15)
    assert due_time("half past midnight tonight", now) == datetime(2026, 1, 2, 0, 30)
    assert due_time("half past midnight", now) == datetime(2026, 1, 1, 0, 30)


def test_evening_before_clock():
    now = datetime(2026, 1, 1, 9)
    assert due_time("tomorrow evening at 12", now) == datetime(2026, 1, 3)
    assert due_time("friday evening at 12", now) == datetime(2026, 1, 3)


def test_relative_evening_before_clock():
    now = datetime(2026, 1, 1, 9)
    assert due_time("day after tomorrow evening at 12", now) == datetime(2026, 1, 4)
    assert due_time("in 2 days evening at 12", now) == datetime(2026, 1, 4)
    assert due_time("day after tomorrow evening at 12 pm", now) == datetime(2026, 1, 3, 12)
    assert due_time("day after tomorrow at 12", now) == datetime(2026, 1, 3, 12)
