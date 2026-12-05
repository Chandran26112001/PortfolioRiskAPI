"""Historical VaR and Expected Shortfall.

Written in plain Python on purpose: plain Python holds the GIL the whole time, so it is a
clear example of CPU-bound work. NumPy releases the GIL inside its vectorised operations
and is 50-100x faster; the full risk engine (Stage 10) would use it, in float64, because VaR
is a statistical estimate where speed matters more than exact decimal digits.
"""

import random
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class VarResult:
    scenarios: int
    confidence: float
    var: float  # loss not exceeded on (confidence) of days, as a positive number
    expected_shortfall: float  # average loss on the days worse than VaR


def simulated_returns(securities: int, days: int, seed: int) -> list[list[float]]:
    """Daily returns per security: a stand-in for real price history (about 1% a day)."""
    rng = random.Random(seed)  # seeded, so the same inputs give the same result
    return [[rng.gauss(0.0, 0.01) for _ in range(securities)] for _ in range(days)]


def historical_var(
    exposures: Sequence[float], daily_returns: Sequence[Sequence[float]], confidence: float = 0.99
) -> VarResult:
    """Apply each past day's returns to today's exposures, then read the worst tail.

    With 1000 days at 99%, the tail is the worst 10 days: VaR is the 10th worst loss,
    Expected Shortfall is the average of those 10 losses.
    """
    pnls = sorted(
        sum(exposure * day_return for exposure, day_return in zip(exposures, day, strict=True))
        for day in daily_returns
    )
    tail_size = max(1, int(len(pnls) * (1 - confidence) + 1e-9))
    tail = pnls[:tail_size]  # the worst days, most negative first
    return VarResult(
        scenarios=len(pnls),
        confidence=confidence,
        var=-tail[-1],
        expected_shortfall=-sum(tail) / tail_size,
    )


# Market values of the GLOBAL-EQ demo fund on 2026-11-27 (see scripts/seed_demo.py).
DEMO_EXPOSURES = [279000.0, 250920.0, 282600.0, 214875.0, 176100.0, -46230.0, 227480.0]


def demo_var(days: int, seed: int = 42) -> VarResult:
    """A self-contained VaR run for the concurrency lab: no database, CPU only."""
    returns = simulated_returns(len(DEMO_EXPOSURES), days, seed)
    return historical_var(DEMO_EXPOSURES, returns)
