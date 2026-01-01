"""
📁 strategy/signals.py
تولید سیگنال ورود و خروج
"""

from typing import Tuple, Optional
from datetime import datetime
import structlog

from config.constants import TradeDirection, ExitReason
from strategy.divergence import DivergenceCalculator
from models.position import Position, PriceData


class SignalGenerator:
    """تولید کننده سیگنال"""
    
    def __init__(self, divergence_calc: DivergenceCalculator):
        self.divergence = divergence_calc
        self.logger = structlog.get_logger("SignalGenerator")
        
        # Signal state
        self._last_signal_time: Optional[datetime] = None
        self._signal_cooldown_seconds: int = 60
    
    def check_entry(
        self,
        threshold: float,
        max_divergence: float,
        min_percentile: float = 70.0
    ) -> Tuple[TradeDirection, float, str]:
        """
        چک سیگنال ورود
        
        Args:
            threshold: حداقل واگرایی برای ورود
            max_divergence: حداکثر واگرایی (بیشتر خطرناک است)
            min_percentile: حداقل percentile برای سیگنال قوی
        
        Returns:
            Tuple[direction, divergence, reason]
        """
        # Check cooldown
        if self._last_signal_time:
            elapsed = (datetime.now() - self._last_signal_time).total_seconds()
            if elapsed < self._signal_cooldown_seconds:
                return TradeDirection.NONE, 0.0, "Signal cooldown"
        
        # Check data availability
        if not self.divergence.has_enough_data:
            return TradeDirection.NONE, 0.0, "Insufficient data"
        
        # Get divergence
        div, btc_change, eth_change, desc = self.divergence.get_detailed()
        
        # Check minimum threshold
        if abs(div) < threshold:
            return TradeDirection.NONE, div, f"Divergence too low: {div:.2f}%"
        
        # Check maximum (too risky)
        if abs(div) > max_divergence:
            return TradeDirection.NONE, div, f"Divergence too high: {div:.2f}%"
        
        # Check percentile for signal strength
        percentile = self.divergence.get_divergence_percentile()
        if percentile < min_percentile:
            return TradeDirection.NONE, div, f"Percentile too low: {percentile:.1f}%"
        
        # Check multi-timeframe confirmation
        mtf = self.divergence.get_multi_timeframe()
        if not self._check_mtf_confirmation(div, mtf):
            return TradeDirection.NONE, div, "No MTF confirmation"
        
        # Determine direction
        if div > 0:
            # ETH overbought -> Long BTC, Short ETH
            direction = TradeDirection.LONG_BTC_SHORT_ETH
            reason = f"ETH overbought by {div:.2f}% (P{percentile:.0f})"
        else:
            # ETH oversold -> Short BTC, Long ETH
            direction = TradeDirection.SHORT_BTC_LONG_ETH
            reason = f"ETH oversold by {abs(div):.2f}% (P{percentile:.0f})"
        
        self._last_signal_time = datetime.now()
        
        self.logger.info(
            "Entry signal generated",
            direction=direction.value,
            divergence=f"{div:.2f}%",
            percentile=f"{percentile:.1f}%"
        )
        
        return direction, div, reason
    
    def _check_mtf_confirmation(self, current_div: float, mtf: dict) -> bool:
        """
        چک تایید چند تایم‌فریم
        حداقل 2 تایم‌فریم باید هم‌جهت باشند
        """
        same_direction_count = 0
        
        for tf, div in mtf.items():
            if (current_div > 0 and div > 0) or (current_div < 0 and div < 0):
                same_direction_count += 1
        
        return same_direction_count >= 2
    
    def check_exit(
        self,
        position: Position,
        prices: PriceData,
        min_profit_pct: float,
        max_hold_minutes: int
    ) -> Tuple[bool, Optional[ExitReason], str]:
        """
        چک سیگنال خروج
        
        Returns:
            Tuple[should_exit, reason, message]
        """
        # Calculate current PnL
        pnl_usd, pnl_pct = position.calculate_pnl(prices)
        
        # Get current divergence
        current_div = self.divergence.get_divergence()
        entry_div = position.entry_divergence
        
        # === Take Profit ===
        if pnl_pct >= min_profit_pct:
            # Check if divergence is also closing
            div_closing = abs(current_div) < abs(entry_div) * 0.6
            
            if div_closing:
                return True, ExitReason.TAKE_PROFIT, \
                    f"TP hit: {pnl_pct:.2f}%, Div closed: {current_div:.2f}%"
        
        # === Stop Loss ===
        if pnl_pct <= -position.stop_loss_pct:
            return True, ExitReason.STOP_LOSS, \
                f"SL hit: {pnl_pct:.2f}%"
        
        # === Trailing Stop ===
        if position.update_trailing_stop(pnl_pct):
            return True, ExitReason.TRAILING_STOP, \
                f"Trailing stop: {pnl_pct:.2f}% (peak: {position.highest_pnl_pct:.2f}%)"
        
        # === Max Hold Time ===
        if position.hold_time_minutes >= max_hold_minutes:
            return True, ExitReason.MAX_HOLD_TIME, \
                f"Max hold time: {position.hold_time_minutes:.0f}min"
        
        # === Divergence Fully Closed ===
        if abs(current_div) < 0.5 and pnl_pct > 0:
            return True, ExitReason.TAKE_PROFIT, \
                f"Divergence closed: {current_div:.2f}%, PnL: {pnl_pct:.2f}%"
        
        return False, None, f"Holding | PnL: {pnl_pct:+.2f}%"
    
    def get_signal_strength(self) -> dict:
        """قدرت سیگنال فعلی"""
        div = self.divergence.get_divergence()
        percentile = self.divergence.get_divergence_percentile()
        is_increasing = self.divergence.is_divergence_increasing()
        
        # Calculate strength score (0-100)
        strength = 0
        
        # Divergence magnitude (max 40 points)
        if abs(div) >= 2.0:
            strength += min(40, abs(div) * 10)
        
        # Percentile (max 30 points)
        if percentile >= 70:
            strength += (percentile - 70) * 1.0
        
        # MTF confirmation (max 20 points)
        mtf = self.divergence.get_multi_timeframe()
        confirmations = sum(1 for v in mtf.values() if (v > 0) == (div > 0))
        strength += confirmations * 5
        
        # Trend (max 10 points)
        if is_increasing:
            strength += 10
        
        return {
            "score": min(100, strength),
            "divergence": div,
            "percentile": percentile,
            "is_increasing": is_increasing,
            "direction": "long_btc" if div > 0 else "short_btc" if div < 0 else "none"
        }