"""Regressions through the public CLI and the actual simulation loop."""
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import main
from src.backtester import Backtester
from src.dynamic_swing import PivotType
from src.metrics import MetricsCalculator
from src.strategy import StrategyStateMachine


def test_offline_demo(tmp_path):
    entry = Path(main.__file__).resolve()
    outputs = tmp_path / 'demo'
    run = subprocess.run(
        [sys.executable, str(entry), '--demo', '--output-dir', str(outputs)],
        cwd=tmp_path, env={**os.environ, 'MPLBACKEND': 'Agg'},
        capture_output=True, text=True, timeout=30, check=True,
    )
    assert 'synthetic BTC' in run.stdout
    assert 'Equity reconciliation PASSED' in run.stdout
    assert 'BACKTEST COMPLETE' in run.stdout
    assert 'trade_id,direction,' in (outputs / 'trade_log.csv').read_text()
    assert (outputs / 'equity_drawdown.png').stat().st_size > 0


@pytest.mark.parametrize('reverse', [False, True])
def test_confirmed_exit_fills_at_next_open_and_reversal_is_sequential(monkeypatch, reverse):
    strategy = StrategyStateMachine()
    satst = iter(SimpleNamespace(flip_up=i == 1, flip_down=False,
                                 trend=-1 if reverse and i >= 3 else 1)
                 for i in range(5))
    pivots = iter([SimpleNamespace(pivot_type=PivotType.HL, price=100, confirmation_bar=0),
                   None, None, SimpleNamespace(pivot_type=PivotType.HH, price=110,
                                               confirmation_bar=3), None])
    monkeypatch.setattr(strategy.sats, 'update', lambda *args: next(satst))
    monkeypatch.setattr(strategy.swing, 'update', lambda *args: next(pivots))
    monkeypatch.setattr(main, 'StrategyStateMachine', lambda **kwargs: strategy)
    prices = [100, 103, 107, 110, 112]
    data = pd.DataFrame(dict(timestamp=pd.date_range('2026-01-01', periods=5, freq='15min'),
                             open=prices, high=prices, low=prices, close=prices, volume=1))
    engine, running = main.run_backtest(data)
    trade, = engine.trades
    assert (trade.entry_bar, trade.exit_bar) == (2, 4)
    assert trade.entry_price == pytest.approx(107 * 1.0005)
    assert trade.exit_price == pytest.approx(112 * 0.9995)
    events = [event['event'] for event in engine.signal_log]
    assert events == ['LONG_ENTRY', 'LONG_EXIT'] + (['SHORT_ENTRY'] if reverse else [])
    assert bool(running.position) is reverse
    if reverse:
        assert running.position.quantity == engine.pending_trade['quantity']
        assert engine.pending_trade['direction'] == 'short'
        assert engine.equity_history[-1] < engine.current_equity  # marked adverse fill
    assert engine.validate_equity_reconciliation()


@pytest.mark.parametrize('direction', ['long', 'short'])
def test_flat_price_round_trip_charges_slippage_only_once(direction):
    engine = Backtester(initial_capital=1000)
    bar = dict(open=100, close=100)
    engine.process_bar(0, '0', bar, {'direction': direction, 'bar': 0}, None)
    engine.process_bar(1, '1', bar, None, {'exit_bar_index': 1})
    assert engine.equity_history[-1] == pytest.approx(999.90)
    engine.process_bar(2, '2', bar, None, None)
    trade, = engine.trades
    assert trade.gross_pnl == 0
    assert trade.commission == pytest.approx(0.10)
    assert trade.slippage == pytest.approx(0.10)
    assert trade.net_pnl == pytest.approx(-0.20)
    assert engine.current_equity == pytest.approx(999.80)
    assert engine.validate_equity_reconciliation()


def test_annualization_uses_the_actual_15_minute_crypto_cadence():
    equity = [100, 101, 100, 102]
    times = pd.date_range('2026-01-01', periods=3, freq='15min')
    metrics = MetricsCalculator([], equity, 100, list(times))
    changes = np.diff(equity) / equity[:-1]
    periods = 365 * 24 * 4
    assert metrics.sharpe_ratio(0) == pytest.approx(changes.mean() / changes.std() * np.sqrt(periods))
    assert metrics.sortino_ratio(0) == pytest.approx(
        changes.mean() / np.sqrt(np.mean(np.minimum(changes, 0)**2)) * np.sqrt(periods))
    irregular = MetricsCalculator([], equity, 100, [times[0], times[1], times[2] + pd.Timedelta(hours=1)])
    assert irregular.sharpe_ratio() is None
    assert irregular.sortino_ratio() is None


def test_confirmed_swing_pivots_gate_entry_and_exit(monkeypatch):
    """Use the real swing engine; isolate only the SATS entry flip."""
    strategy = StrategyStateMachine()
    strategy.swing.swing_period = 2
    sats_states = iter(SimpleNamespace(flip_up=i == 13, flip_down=False, trend=1)
                      for i in range(17))
    monkeypatch.setattr(strategy.sats, 'update', lambda *args: next(sats_states))
    monkeypatch.setattr(main, 'StrategyStateMachine', lambda **kwargs: strategy)
    # First low (bar 5) is an unclassified anchor. The higher low on bar 11
    # confirms on 12, and the higher high on bar 14 confirms on 15.
    prices = [100, 105, 110, 107, 101, 96, 100, 110, 115, 112, 107, 103,
              108, 114, 118, 114, 110]
    data = pd.DataFrame(dict(timestamp=pd.date_range('2026-01-01', periods=17, freq='15min'),
                             open=prices, high=np.array(prices) + 2,
                             low=np.array(prices) - 2, close=prices, volume=1))
    engine, running = main.run_backtest(data)
    trade, = engine.trades
    assert (trade.entry_bar, trade.exit_bar) == (14, 16)
    assert [event['signal_bar'] for event in engine.signal_log] == [13, 15]
    assert trade.entry_price == pytest.approx(118 * 1.0005)
    assert trade.exit_price == pytest.approx(110 * 0.9995)
    assert running.position is None
    assert engine.equity_history[-1] == pytest.approx(engine.initial_capital + trade.net_pnl)
    assert engine.validate_equity_reconciliation()
