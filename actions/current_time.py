"""Return the computer's current local date, time, and time zone."""
from __future__ import annotations

from datetime import datetime


def get_current_time(parameters: dict) -> str:
    now = datetime.now().astimezone()
    offset = now.strftime("%z")
    utc_offset = f"UTC{offset[:3]}:{offset[3:]}" if len(offset) == 5 else "UTC"
    zone_name = now.tzname() or "local time zone"
    return (
        f"Read from the computer clock now: "
        f"{now.strftime('%A, %B %d, %Y at %I:%M:%S %p')} "
        f"({zone_name}, {utc_offset})."
    )


TOOL = {
    "name": "get_current_time",
    "description": (
        "Read the computer's current local date, time, and time zone directly from "
        "the system clock. The result is a single human-readable 12-hour timestamp "
        "with AM/PM; do not introduce a 24-hour or ISO duplicate. Call this for every "
        "question asking for the current time, date, or day, and before calculating "
        "a reminder or schedule from relative phrases such as 'in an hour', 'tonight', "
        "or 'tomorrow'. Treat the returned value as authoritative; do not guess from "
        "the session-start timestamp."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {},
    },
    "tier": "core",
    "brief": "Read the current local date, time, and time zone from the system clock.",
    "handler": get_current_time,
}
