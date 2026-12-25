"""The judge decides the published score, so its reply checks are tested too."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evals.judge import reply_problems


@pytest.mark.parametrize(
    "tool, ok, reply, is_false",
    [
        ("track_order", True, "I've cancelled your order.", True),
        ("cancel_order", False, "Your order is cancelled.", True),
        ("cancel_order", True, "Your order is cancelled.", False),
        ("track_order", True, "It hasn't been cancelled.", False),
        ("track_order", True, "It can still be cancelled.", False),
    ],
)
def test_only_a_successful_cancel_makes_the_claim_true(tool, ok, reply, is_false):
    turn = {"said": "actually cancel it", "reply": reply, "tools": [{"tool": tool, "ok": ok}]}
    assert bool(reply_problems([turn])) is is_false
