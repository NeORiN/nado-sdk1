"""
📁 risk/correlation.py
محاسبه همبستگی BTC/ETH
"""

from typing import List, Dict, Any, Optional
from collections import deque
from datetime import datetime
import structlog

from utils.math import (
    calculate_returns,
    calculate_pearson_correlation,
    calculate_volatility,
    calculate_percentile
)
from config.constants import X18


class CorrelationCalculator:
    """محاسبه‌گر همبستگی"""
    
    def __init__(self, max_samples: int = 1000):
        self.logger = structlog.get_logger("CorrelationCalculator")
        self.max_samples = max_samples
        
        # Price history
        self.btc_prices: deque = deque(maxlen=max_samples)
        self.eth_prices: deque = deque(maxlen=max_samples)
        self.timestamps: deque = deque(maxlen=max_samples)
        
        # Calculated values
        self._current_correlation: float = 0.85  # Default
        self._correlation_history: deque = deque(maxlen=100)
        self._btc_volatility: float = 0.0
        self._eth_volatility: float = 0.0
        self._last_update: Optional[datetime] = None
    
    @property
    def current(self) -> float:
        """همبستگی فعلی"""
        return self._current_correlation
    
    @property
    def btc_volatility(self) -> float:
        """volatility بیتکوین"""
        return self._btc_volatility
    
    @property
    def eth_volatility(self) -> float:
        """volatility اتریوم"""
        return self._eth_volatility
    
    @property
    def samples_count(self) -> int:
        """تعداد نمونه‌های موجود"""
        return len(self.btc_prices)
    
    def add_price(self, btc_price: float, eth_price: float, timestamp: Optional[datetime] = None):
        """اضافه کردن قیمت جدید"""
        if timestamp is None:
            timestamp = datetime.now()
        
        self.btc_prices.append(btc_price)
        self.eth_prices.append(eth_price)
        self.timestamps.append(timestamp)
        
        # Update calculations if enough data
        if len(self.btc_prices) >= 20:
            self._calculate()
    
    def update_from_candles(
        self,
        btc_candles: Dict[str, Any],
        eth_candles: Dict[str, Any]
    ):
        """
        آپدیت از کندل‌استیک‌ها
        """
        btc_list = btc_candles.get("candlesticks", [])
        eth_list = eth_candles.get("candlesticks", [])
        
        if not btc_list or not eth_list:
            self.logger.warning("Empty candle data received")
            return
        
        # Clear existing data
        self.btc_prices.clear()
        self.eth_prices.clear()
        self.timestamps.clear()
        
        # Parse candles (they come in descending order)
        for btc_candle, eth_candle in zip(reversed(btc_list), reversed(eth_list)):
            btc_close = float(btc_candle.get("close_x18", 0)) / X18
            eth_close = float(eth_candle.get("close_x18", 0)) / X18
            timestamp = datetime.fromtimestamp(btc_candle.get("timestamp", 0))
            
            if btc_close > 0 and eth_close > 0:
                self.btc_prices.append(btc_close)
                self.eth_prices.append(eth_close)
                self.timestamps.append(timestamp)
        
        if len(self.btc_prices) >= 20:
            self._calculate()
            self.logger.info(
                "Correlation updated from candles",
                samples=len(self.btc_prices),
                correlation=f"{self._current_correlation:.4f}"
            )
    
    def _calculate(self):
        """محاسبه مجدد همبستگی و volatility"""
        btc_list = list(self.btc_prices)
        eth_list = list(self.eth_prices)
        
        # Calculate returns
        btc_returns = calculate_returns(btc_list)
        eth_returns = calculate_returns(eth_list)
        
        if len(btc_returns) < 10:
            return
        
        # Correlation
        self._current_correlation = calculate_pearson_correlation(btc_returns, eth_returns)
        self._correlation_history.append(self._current_correlation)
        
        # Volatility (annualized, assuming 5-min candles)
        periods_per_year = 365 * 24 * 12  # 5-min candles
        self._btc_volatility = calculate_volatility(btc_returns) * (periods_per_year ** 0.5) * 100
        self._eth_volatility = calculate_volatility(eth_returns) * (periods_per_year ** 0.5) * 100
        
        self._last_update = datetime.now()
    
    def get_correlation_percentile(self) -> float:
        """
        percentile همبستگی فعلی نسبت به تاریخچه
        مقدار پایین = همبستگی غیرعادی پایین = خطرناک
        """
        if len(self._correlation_history) < 10:
            return 50.0
        
        return calculate_percentile(
            self._current_correlation,
            list(self._correlation_history)
        )
    
    def is_correlation_healthy(self, min_threshold: float = 0.7) -> bool:
        """آیا همبستگی سالم است؟"""
        return self._current_correlation >= min_threshold
    
    def get_rolling_correlation(self, window: int = 20) -> float:
        """همبستگی rolling با window مشخص"""
        if len(self.btc_prices) < window:
            return self._current_correlation
        
        btc_window = list(self.btc_prices)[-window:]
        eth_window = list(self.eth_prices)[-window:]
        
        btc_returns = calculate_returns(btc_window)
        eth_returns = calculate_returns(eth_window)
        
        return calculate_pearson_correlation(btc_returns, eth_returns)
    
    def get_stats(self) -> Dict[str, Any]:
        """آمار کامل"""
        return {
            "current_correlation": self._current_correlation,
            "btc_volatility": self._btc_volatility,
            "eth_volatility": self._eth_volatility,
            "samples": len(self.btc_prices),
            "correlation_percentile": self.get_correlation_percentile(),
            "is_healthy": self.is_correlation_healthy(),
            "last_update": self._last_update.isoformat() if self._last_update else None
        }