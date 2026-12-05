"""Unit tests for historical VaR and Expected Shortfall: small inputs, worked out by hand."""

import pytest

from app.risk.var import demo_var, historical_var, simulated_returns


def test_var_is_the_worst_loss_in_the_tail() -> None:
    # One security worth 100; 100 days with returns -10%, -9%, ..., +89%.
    returns = [[r / 100] for r in range(-10, 90)]

    result = historical_var([100.0], returns, confidence=0.99)

    # Tail = worst 1% of 100 days = 1 day: the -10% day, a loss of 10.
    assert result.scenarios == 100
    assert result.var == pytest.approx(10.0)
    assert result.expected_shortfall == pytest.approx(10.0)


def test_expected_shortfall_averages_the_tail() -> None:
    returns = [[r / 100] for r in range(-10, 90)]

    result = historical_var([100.0], returns, confidence=0.95)

    # Tail = worst 5 days: losses 10, 9, 8, 7, 6. VaR = 6, ES = their average, 8.
    assert result.var == pytest.approx(6.0)
    assert result.expected_shortfall == pytest.approx(8.0)


def test_short_position_loses_when_prices_rise() -> None:
    returns = [[0.05], [-0.01]] * 50

    result = historical_var([-100.0], returns, confidence=0.99)

    assert result.var == pytest.approx(5.0)


def test_expected_shortfall_is_never_below_var() -> None:
    result = demo_var(days=2_000)

    assert result.expected_shortfall >= result.var > 0


def test_simulation_is_repeatable_with_the_same_seed() -> None:
    assert simulated_returns(3, 10, seed=7) == simulated_returns(3, 10, seed=7)
    assert simulated_returns(3, 10, seed=7) != simulated_returns(3, 10, seed=8)
