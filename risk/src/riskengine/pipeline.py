"""The decision pipeline (S4-02): refuse everything until the real checks exist.

S4-03 (equity and the capital floor), S4-05 (daily loss), S4-04 and S4-06 (exposure caps) add the
checks one by one. Until then every valid request is refused with ``not_implemented``. The
pipeline never raises to its caller: :func:`decide_safely` turns any exception into a refusal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final, Literal

from riskengine.contracts import ApprovalRequest

__all__ = ["NOT_IMPLEMENTED", "PIPELINE_ERROR", "Decision", "decide", "decide_safely"]

NOT_IMPLEMENTED: Final = "not_implemented"
PIPELINE_ERROR: Final = "pipeline_error"


@dataclass(frozen=True)
class Decision:
    decision: Literal["approve", "refuse"]
    reasons: tuple[str, ...]
    quantity: Decimal | None = None
    client_order_id: str | None = None
    risk_amount: Decimal | None = None
    details: dict[str, str] = field(default_factory=dict)


def decide(request: ApprovalRequest) -> Decision:
    return Decision("refuse", (NOT_IMPLEMENTED,))


def decide_safely(request: ApprovalRequest) -> Decision:
    """:func:`decide`, but any exception is a refusal (fail closed)."""
    try:
        return decide(request)
    except Exception:
        return Decision("refuse", (PIPELINE_ERROR,))
