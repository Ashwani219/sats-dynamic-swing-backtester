"""Unit Tests for Dynamic Swing Engine"""

from src.dynamic_swing import DynamicSwingEngine, PivotType


class TestDynamicSwingEngine:
    """Test Dynamic Swing engine implementation."""

    def test_initialization(self):
        """Test Dynamic Swing initialization."""
        swing = DynamicSwingEngine(swing_period=50)
        assert swing.swing_period == 50
        assert swing.direction == 1
        assert len(swing.confirmed_pivots) == 0

    def test_single_bar_update(self):
        """Test update for single bar."""
        swing = DynamicSwingEngine()
        pivot = swing.update(high=100.0, low=90.0, close=95.0)
        
        # No pivot on first bar
        assert pivot is None
        assert len(swing.confirmed_pivots) == 0

    def test_direction_tracking(self):
        """Test direction state tracking."""
        swing = DynamicSwingEngine(swing_period=5)
        
        # Uptrend
        for i in range(10):
            swing.update(high=100.0 + i, low=90.0 + i, close=95.0 + i)
        
        assert swing.direction == 1

    @staticmethod
    def feed(swing, prices):
        return [swing.update(price + 2, price - 2, price) for price in prices]

    def test_pivot_confirmation_no_lookahead(self):
        swing = DynamicSwingEngine(swing_period=2)
        # With period 2 and rising/declining ranges, the first down candle
        # confirms the preceding high. The next up candle confirms the low.
        prices = [100, 105, 110, 107, 101, 96, 100]
        assert self.feed(swing, prices[:3]) == [None, None, None]
        high, _, _, low = self.feed(swing, prices[3:])
        assert (high.bar_index, high.confirmation_bar, high.price, high.direction) == (2, 3, 112, -1)
        assert (low.bar_index, low.confirmation_bar, low.price, low.direction) == (5, 6, 94, 1)
        assert high.pivot_type == low.pivot_type == PivotType.NONE
        # Neither has a same-side predecessor, so neither qualifies for trade.
        assert swing.get_latest_hh() is None
        assert swing.get_latest_hl() is None

    def test_hl_detection_and_latest_boundary(self):
        swing = DynamicSwingEngine(swing_period=2)
        # Lows at bars 5/11/17 are 94, 101, and 103. Each is confirmed
        # by the following up candle, so the latter two are higher lows.
        prices = [100, 105, 110, 107, 101, 96, 100, 110, 115, 112,
                  107, 103, 108, 114, 118, 114, 110, 105, 108]
        self.feed(swing, prices)
        highs = [pivot for pivot in swing.confirmed_pivots if pivot.pivot_type == PivotType.HH]
        assert [(pivot.bar_index, pivot.confirmation_bar, pivot.price) for pivot in highs] == [
            (8, 9, 117), (14, 15, 120)
        ]
        lows = [pivot for pivot in swing.confirmed_pivots if pivot.pivot_type == PivotType.HL]
        assert [(pivot.bar_index, pivot.confirmation_bar, pivot.price) for pivot in lows] == [
            (11, 12, 101), (17, 18, 103)
        ]
        assert swing.get_latest_hl(after_bar=17) == lows[-1]
        assert swing.get_latest_hl(after_bar=18) is None

    def test_lower_high_and_lower_low_use_same_side_reference(self):
        swing = DynamicSwingEngine(swing_period=2)
        # 107 is below the prior high 112, but above the preceding low 88.
        # Classifying with that opposite-side price would report a false HH.
        self.feed(swing, [100, 110, 90, 105, 85, 100])
        lower_high = swing.get_latest_lh()
        assert (lower_high.bar_index, lower_high.confirmation_bar, lower_high.price) == (3, 4, 107)
        lower_low = swing.get_latest_ll()
        assert (lower_low.bar_index, lower_low.confirmation_bar, lower_low.price) == (4, 5, 83)

    def test_no_pivot_reuse(self):
        swing = DynamicSwingEngine(swing_period=2)
        _, _, _, first, *_ = self.feed(swing, [100, 105, 110, 107, 101, 96, 100])
        # After that high is confirmed, equal bars leave the tracked extrema
        # unchanged. More up candles don't emit any pivot until a reversal.
        assert self.feed(swing, [100, 100, 101, 102, 103]) == [None] * 5
        assert sum(p.bar_index == first.bar_index and p.direction == first.direction
                   for p in swing.confirmed_pivots) == 1

    def test_same_side_equal_extreme_keeps_existing_classification_convention(self):
        swing = DynamicSwingEngine(swing_period=2)
        self.feed(swing, [100, 110, 90, 110, 90, 100])
        assert swing.get_latest_hh() is None  # Equal high isn't higher.
        assert swing.get_latest_hl() is None  # Equal low isn't higher.

    def test_history_tracking(self):
        """Test that history is tracked."""
        swing = DynamicSwingEngine()
        
        for i in range(10):
            swing.update(high=100.0 + i, low=90.0 + i, close=95.0 + i)
        
        assert len(swing.history["high"]) == 10
        assert len(swing.history["low"]) == 10
        assert len(swing.history["close"]) == 10
