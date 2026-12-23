"""Order status as a pure function of time. Nothing here touches the database."""

from datetime import datetime, timedelta

# How far through the ETA each step begins.
STAGES = [
    ("PLACED", 0.0),
    ("ACCEPTED", 0.1),
    ("PREPARING", 0.3),
    ("OUT_FOR_DELIVERY", 0.6),
    ("DELIVERED", 1.0),
]
ALLOWED_TRANSITIONS = {
    "PLACED": {"ACCEPTED", "CANCELLED"},
    "ACCEPTED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"OUT_FOR_DELIVERY"},
    "OUT_FOR_DELIVERY": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}


def can_move(current: str, new: str) -> bool:
    return new in ALLOWED_TRANSITIONS[current]


def timeline(
    placed_at: datetime,
    eta_minutes: int,
    cancelled_at: datetime | None,
    now: datetime,
    sim_speed: float,
) -> list[tuple[str, datetime]]:
    """Every status reached by now, oldest first. The last one is the current status."""
    duration = timedelta(minutes=eta_minutes) / sim_speed
    end = cancelled_at or now
    events = [
        (status, placed_at + duration * fraction)
        for status, fraction in STAGES
        if placed_at + duration * fraction <= end
    ]
    if cancelled_at:
        events.append(("CANCELLED", cancelled_at))
    return events
