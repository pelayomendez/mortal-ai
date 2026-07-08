"""Tests for the core clock: lifespan parsing, remaining math, dead boundary."""

import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mortal.clock import (  # noqa: E402
    Clock,
    ClockError,
    fmt_duration,
    new_clock,
    parse_lifespan,
)


# -- parse_lifespan --------------------------------------------------------- #

@pytest.mark.parametrize("text,seconds", [
    ("90s", 90),
    ("30m", 1800),
    ("2h", 7200),
    ("2h30m", 9000),
    ("24h", 86400),
    ("7d", 604800),
    ("1h2m5s", 3725),
    ("  45m  ", 2700),
])
def test_parse_lifespan_valid(text, seconds):
    assert parse_lifespan(text) == seconds


@pytest.mark.parametrize("text", ["", "hello", "30x", "m", "-5m", "0s", "30 apples"])
def test_parse_lifespan_invalid(text):
    with pytest.raises(ClockError):
        parse_lifespan(text)


# -- fmt_duration ----------------------------------------------------------- #

@pytest.mark.parametrize("seconds,expected", [
    (5, "5s"),
    (65, "1m 5s"),
    (3725, "1h 2m 5s"),
    (90000, "1d 1h 0m 0s"),
    (-6, "-6s"),
])
def test_fmt_duration(seconds, expected):
    assert fmt_duration(seconds) == expected


# -- Clock lifecycle -------------------------------------------------------- #

def test_new_clock_sets_deadline():
    now = 1_000_000
    c = new_clock("30m", now=now)
    assert c.born == now
    assert c.deadline == now + 1800
    assert c.lifespan == "30m"
    assert c.mode == "file"


def test_alive_then_dead_boundary():
    now = 1_000_000
    c = new_clock("10s", now=now)
    assert not c.is_dead(now=now)
    assert c.is_dead(now=now + 10)     # boundary: remaining == 0 -> dead
    assert c.is_dead(now=now + 11)
    assert c.remaining(now=now + 3) == 7


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / ".mortal" / "clock.json"
    c = new_clock("1h", now=2_000_000)
    c.save(path)
    loaded = Clock.load(path)
    assert loaded == c


def test_load_missing_raises(tmp_path):
    with pytest.raises(ClockError):
        Clock.load(tmp_path / "nope.json")


def test_load_corrupt_raises(tmp_path):
    p = tmp_path / "clock.json"
    p.write_text("{not json")
    with pytest.raises(ClockError):
        Clock.load(p)


def test_load_missing_field_raises(tmp_path):
    p = tmp_path / "clock.json"
    p.write_text(json.dumps({"born": 1, "lifespan": "1h"}))  # no deadline
    with pytest.raises(ClockError):
        Clock.load(p)
