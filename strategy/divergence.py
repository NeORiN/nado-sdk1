"""
📁 strategy/divergence.py
محاسبه واگرایی BTC/ETH
"""

from typing import Tuple, List, Optional
from collections import deque
from datetime import datetime, timedelta
import structlog

from utils.math import calculate_pct_change, calculate_percentile


class DivergenceCalculator:
    """محاسبه‌گر واگرایی قیمتی"""
    
    def __init__(
        self,
        lookback_minutes: int = 60,
        update_interval_seconds: int = 2
    ):
        self.logger = structlog.get_logger("DivergenceCalculator")
        self.lookback_minutes = lookback_minutes
        self.update_interval = update_interval_seconds
        
        # Calculate max samples
        self.max_samples = (lookback_minutes * 60) // update_interval_seconds
        
        # Price history
        self.btc_prices: deque = deque(maxlen=self.max_samples)
        self.eth_prices: deque = deque(maxlen=self.max_samples)
        self.timestamps: deque = deque(maxlen=self.max_samples)
        
        # Divergence history
        self.divergence_history: deque = deque(maxlen=1000)
        
        # Last values
        self._last_divergence: float = 0.0
        self._last_btc_change: float = 0.0
        self._last_eth_change: float = 0.0
    
    @property
    def has_enough_data(self) -> bool:
        """آیا داده کافی داریم؟"""
        return len(self.btc_prices) >= 30  # At least 1 minute of data
    
    @property
    def samples_count(self) -> int:
        return len(self.btc_prices)
    
    def add_price(
        self,
        btc_price: float,
        eth_price: float,
        timestamp: Optional[datetime] = None
    ):
        """اضافه کردن قیمت جدید"""
        if timestamp is None:
            timestamp = datetime.now()
        
        self.btc_prices.append(btc_price)
        self.eth_prices.append(eth_price)
        self.timestamps.append(timestamp)
        
        # Update divergence
        if self.has_enough_data:
            div, _, _ = self._calculate()
            self.divergence_history.append(div)
    
    def get_divergence(self) -> float:
        """دریافت واگرایی فعلی"""
        if not self.has_enough_data:
            return 0.0
        
        divergence, _, _ = self._calculate()
        return divergence
    
    def get_detailed(self) -> Tuple[float, float, float, str]:
        """
        دریافت اطلاعات کامل
        Returns: (divergence, btc_change, eth_change, description)
        """
        if not self.has_enough_data:
            return 0.0, 0.0, 0.0, "insufficient_data"
        
        divergence, btc_change, eth_change = self._calculate()
        
        if divergence > 0:
            desc = f"ETH +{divergence:.2f}% vs BTC (ETH overbought)"
        elif divergence < 0:
            desc = f"ETH {divergence:.2f}% vs BTC (ETH oversold)"
        else:
            desc = "No divergence"
        
        return divergence, btc_change, eth_change, desc
    
    def _calculate(self) -> Tuple[float, float, float]:
        """
        محاسبه واگرایی
        Returns: (divergence_pct, btc_change_pct, eth_change_pct)
        """
        btc_start = self.btc_prices[0]
        btc_end = self.btc_prices[-1]
        eth_start = self.eth_prices[0]
        eth_end = self.eth_prices[-1]
        
        btc_change = calculate_pct_change(btc_start, btc_end)
        eth_change = calculate_pct_change(eth_start, eth_end)
        
        divergence = eth_change - btc_change
        
        self._last_divergence = divergence
        self._last_btc_change = btc_change
        self._last_eth_change = eth_change
        
        return divergence, btc_change, eth_change
    
    def get_divergence_percentile(self) -> float:
        """
        percentile واگرایی فعلی نسبت به تاریخچه
        مقدار بالا = واگرایی غیرعادی = سیگنال قوی‌تر
        """
        if len(self.divergence_history) < 50:
            return 50.0
        
        current = self.get_divergence()
        return calculate_percentile(
            abs(current),
            [abs(d) for d in self.divergence_history]
        )
    
    def get_divergence_for_period(self, minutes: int) -> float:
        """واگرایی برای یک بازه زمانی خاص"""
        samples_needed = (minutes * 60) // self.update_interval
        
        if len(self.btc_prices) < samples_needed:
            return self.get_divergence()
        
        btc_start = list(self.btc_prices)[-samples_needed]
        btc_end = list(self.btc_prices)[-1]
        eth_start = list(self.eth_prices)[-samples_needed]
        eth_end = list(self.eth_prices)[-1]
        
        btc_change = calculate_pct_change(btc_start, btc_end)
        eth_change = calculate_pct_change(eth_start, eth_end)
        
        return eth_change - btc_change
    
    def get_multi_timeframe(self) -> dict:
        """واگرایی در چند تایم‌فریم"""
        return {
            "5m": self.get_divergence_for_period(5),
            "15m": self.get_divergence_for_period(15),
            "30m": self.get_divergence_for_period(30),
            "1h": self.get_divergence_for_period(60),
        }
    
    def is_divergence_increasing(self, window: int = 10) -> bool:
        """آیا واگرایی در حال افزایش است؟"""
        if len(self.divergence_history) < window:
            return False
        
        recent = list(self.divergence_history)[-window:]
        older = list(self.divergence_history)[-window*2:-window] if len(self.divergence_history) >= window*2 else recent
        
        return abs(sum(recent)/len(recent)) > abs(sum(older)/len(older))
    
    def get_stats(self) -> dict:
        """آمار کامل"""
        div, btc, eth, desc = self.get_detailed()
        
        return {
            "divergence": div,
            "btc_change": btc,
            "eth_change": eth,
            "description": desc,
            "percentile": self.get_divergence_percentile(),
            "samples": self.samples_count,
            "is_increasing": self.is_divergence_increasing(),
            "multi_tf": self.get_multi_timeframe()
        }