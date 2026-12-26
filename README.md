# SATS + Dynamic Swing Anchored VWAP Backtester

Research-grade Python backtester for the combined SATS (Self-Aware Trend System) and Dynamic Swing Anchored VWAP strategy on BTC 15-minute candles.

## Project Overview

This backtester implements a forward-only research implementation of:

1. **SATS (Self-Aware Trend System)** [WillyAlgoTrader]
   - Adaptive SuperTrend with Trend Quality Index (TQI)
   - Character-flip detection for trend reversal
   - BUY/SELL flip events for trade entry

2. **Dynamic Swing Anchored VWAP** [Zeiierman]
   - Swing pivot detection (HH, HL, LH, LL)
   - Forward-only confirmation (no lookahead)
   - Structure-based trade management

## Strategy Rules

### Entry Logic

**LONG Entry:**
1. NEW HL (Higher Low) confirmed by Dynamic Swing
2. Followed by NEW SATS BUY flip (after HL confirmation)
3. Entry at next bar OPEN

**SHORT Entry:**
1. NEW HH (Higher High) confirmed by Dynamic Swing
2. Followed by NEW SATS SELL flip (after HH confirmation)
3. Entry at next bar OPEN

### Exit Logic

**LONG Exit:**
- Closes on NEW HH confirmed after entry
- At HH, inspect CURRENT SATS trend state:
  - If BULLISH: close LONG, stay FLAT
  - If BEARISH: close LONG, open SHORT (next bar)

**SHORT Exit:**
- Closes on NEW HL confirmed after entry
- At HL, inspect CURRENT SATS trend state:
  - If BEARISH: close SHORT, stay FLAT
  - If BULLISH: close SHORT, open LONG (next bar)

### Critical Rules

- **No reuse**: Old structure events/SATS flips cannot be reused
- **No lookahead**: Confirm only on completed bars
- **No simultaneous exposure**: Close then open sequentially
- **SATS ignored in trade**: While holding position, ignore all SATS signals except at exit
- **Current state matters**: Use persistent SATS trend state for reversals, not new flips

## Position Sizing

- 10% of current equity per trade
- No fixed stop loss (Dynamic Swing structure exits)
- No fixed take profit (Dynamic Swing structure exits)

## Transaction Costs

- Commission: 0.05% per execution
- Slippage: 0.05% adverse per execution
- Applied to both entry and exit. Commissions use the unadjusted open
  notional. The slippage appears in the fill prices and is not charged again.
  The trade log shows gross P&L at unadjusted opens, separate commission and
  slippage amounts, and the result net of both.

## Data

- **Instrument**: BTC/USD (15-minute candles)
- **Period**: Determined by the user-supplied dataset; no exchange candles are bundled
- **Source**: Local OHLCV CSV or the built-in synthetic demo

## Files Structure

```
sats-dynamic-swing-backtester/
├── src/
│   ├── sats_engine.py           # SATS indicator implementation
│   ├── dynamic_swing.py         # Dynamic Swing pivot detection
│   ├── strategy.py              # Combined strategy state machine
│   ├── backtester.py            # Core backtesting engine
│   ├── metrics.py               # Performance metrics & reporting
│   └── validation.py            # Unit tests & validation
├── tests/
│   ├── test_sats.py             # SATS unit tests
│   ├── test_dynamic_swing.py    # Dynamic Swing unit tests
│   ├── test_strategy.py         # Strategy state machine tests
│   └── test_backtester.py       # Integration tests
├── data/
│   ├── raw/                     # Downloaded OHLCV data
│   └── processed/               # Cleaned & validated data
├── outputs/
│   ├── trade_log.csv            # All trades with P&L
│   ├── signal_log.csv           # All signals & structure events
│   ├── equity_curve.png         # Equity progression
│   ├── drawdown.png             # Drawdown chart
│   ├── strategy_chart.png       # Price + entries/exits
│   ├── qa_chart.png             # Validation chart
│   └── research_report.md       # Final results & analysis
├── requirements.txt             # Python dependencies
└── main.py                      # Entry point

```

## Installation

```bash
git clone https://github.com/Ashwani219/sats-dynamic-swing-backtester.git
cd sats-dynamic-swing-backtester
python -m pip install -r requirements.txt
python main.py --demo --output-dir outputs
```

The demo runs entirely offline using seeded, synthetic 15-minute candles.
It exercises the pipeline, not the strategy's performance on real BTC data.
For your own local data:

```bash
python main.py --csv path/to/btc_15m.csv --output-dir outputs
python -m pytest -q
```

The CSV needs `timestamp,open,high,low,close,volume`. With no options, the
program uses `data/processed/btc_15m.csv` if present or falls back to the
synthetic demo. It produces `trade_log.csv` and `equity_drawdown.png`.

## Key Implementation Details

### SATS Engine
- Uses this implementation’s Crypto 24/7 preset parameters
- Persistent trend state (stTrend)
- BUY/SELL flip events (state transitions only)
- TQI (Trend Quality Index) computation
- Character-flip detection
- No lookahead

### Dynamic Swing Engine
- Pivot detection via highest/lowest bars
- Forward-only confirmation (no backdating)
- Direction state tracking
- Confirmed highs compare only with prior confirmed highs, and confirmed lows
  only with prior confirmed lows. The first confirmed high and low are
  unclassified reference points; they do not qualify for entries or exits.
- The initial candle only seeds both candidates. Each event is available at
  its confirmation candle, not at the earlier extreme candle.

### Strategy State Machine
- 4 explicit states: FLAT_WAIT_LONG, LONG, FLAT_WAIT_SHORT, SHORT
- Qualifying HL/HH tracking with timestamps
- Latest SATS flip tracking with timestamps
- Entry/exit sequencing rules
- Reversal logic (current state check)
- No position overlap

### Backtester
- Bar-by-bar forward simulation
- Next-bar-open execution
- Equity accounting & reconciliation
- Cost tracking (commission + slippage)
- Trade log with full metadata
- Signal/structure event log

## Validation

- Hand-crafted test cases for all pivots
- Controlled SATS previous-band crossing tests
- No-lookahead verification
- Execution timing tests
- Equity reconciliation checks
- Unit tests for all major components

## Research Outputs

1. **Trade Log**: entry/exit prices, P&L, costs, timing
2. **Signal Log**: all indicators, state, structure events
3. **Equity Curve**: cumulative returns over time
4. **Drawdown Analysis**: peak-to-trough and recovery
5. **Performance Metrics**: Sharpe, Sortino, win rate, etc.
6. **Research Report**: full findings and methodology

## Important Assumptions

- **Perpetual/Leverage Model**: SHORT selling is allowed (BTC perpetual equivalent)
- **No Funding Costs**: Funding rates not modeled in v1
- **Execution at OHLC**: Entry and exit fill at the open following the
  confirmed signal, with exit before entry on a reversal. Open positions
  are marked to market at each close and are not forced closed at the end.
  The trade log contains closed trades only; final equity includes open P&L.
- **No Slippage Optimization**: Flat 0.05% adverse
- **No Optimization**: Baseline only, no parameter tuning

## Performance Metrics

Final report includes:

- Total return %
- Net P&L
- Win rate
- Profit factor
- Average winner / loser
- Sharpe and Sortino: annualized at 35,040 periods (365 days of 15-minute
  crypto bars; 2% annual risk-free rate). Missing or irregular timestamps,
  nonpositive equity, or undefined risk denominators result in N/A.
- Maximum drawdown
- Trade count (Long/Short)
- Exposure %
- Holding time analysis

## Limitations & Future Work

- No stop-loss independent of structure (by design)
- No trailing stops
- No partial exits
- No dynamic position sizing
- v1 baseline only (no optimization)
- Tests verify the Python simulation and indicator behavior on deterministic
  fixtures. Exact TradingView/Pine parity is not established; independent
  bar-by-bar exports from the original scripts are needed for that check.

---

**Status**: Implementation in progress  
**Version**: 1.0.0  
**Author**: Ashwani219  
**License**: Research Use Only