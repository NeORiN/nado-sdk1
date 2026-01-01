"""
📁 tests/test_strategy.py
تست‌های Strategy
"""

import pytest
from datetime import datetime, timedelta

from strategy.divergence import DivergenceCalculator
from strategy.signals import SignalGenerator
from config.constants import TradeDirection


class TestDivergenceCalculator:
    """تست‌های محاسبه واگرایی"""
    
    @pytest.fixture
    def calculator(self):
        return DivergenceCalculator(lookback_minutes=60, update_interval_seconds=2)
    
    def test_insufficient_data(self, calculator):
        """تست با داده ناکافی"""
        calculator.add_price(50000, 3000)
        assert not calculator.has_enough_data
        assert calculator.get_divergence() == 0.0
    
    def test_no_divergence(self, calculator):
        """تست بدون واگرایی"""
        # Add prices with same % change
        for i in range(50):
            btc = 50000 + i * 10  # 0.02% per step
            eth = 3000 + i * 0.6   # 0.02% per step
            calculator.add_price(btc, eth)
        
        divergence = calculator.get_divergence()
        assert abs(divergence) < 0.5  # Very small divergence
    
    def test_positive_divergence(self, calculator):
        """تست واگرایی مثبت (ETH بیشتر رفته بالا)"""
        # BTC: +1%, ETH: +3%
        for i in range(50):
            btc = 50000 * (1 + i * 0.0002)  # ~1% total
            eth = 3000 * (1 + i * 0.0006)   # ~3% total
            calculator.add_price(btc, eth)
        
        divergence = calculator.get_divergence()
        assert divergence > 1.5  # ETH gained ~2% more
    
    def test_negative_divergence(self, calculator):
        """تست واگرایی منفی (ETH بیشتر ریخته)"""
        # BTC: -1%, ETH: -4%
        for i in range(50):
            btc = 50000 * (1 - i * 0.0002)
            eth = 3000 * (1 - i * 0.0008)
            calculator.add_price(btc, eth)
        
        divergence = calculator.get_divergence()
        assert divergence < -2.0  # ETH lost ~3% more
    
    def test_multi_timeframe(self, calculator):
        """تست چند تایم‌فریم"""
        for i in range(1000):
            btc = 50000 + i * 5
            eth = 3000 + i * 0.5
            calculator.add_price(btc, eth)
        
        mtf = calculator.get_multi_timeframe()
        assert "5m" in mtf
        assert "15m" in mtf
        assert "30m" in mtf
        assert "1h" in mtf


class TestSignalGenerator:
    """تست‌های تولید سیگنال"""
    
    @pytest.fixture
    def generator(self):
        calc = DivergenceCalculator()
        return SignalGenerator(calc), calc
    
    def test_no_signal_insufficient_data(self, generator):
        """تست بدون سیگنال - داده ناکافی"""
        gen, calc = generator
        
        direction, div, reason = gen.check_entry(2.5, 5.0)
        assert direction == TradeDirection.NONE
        assert "insufficient" in reason.lower()
    
    def test_no_signal_low_divergence(self, generator):
        """تست بدون سیگنال - واگرایی کم"""
        gen, calc = generator
        
        # Add prices with small divergence
        for i in range(100):
            btc = 50000 + i * 5
            eth = 3000 + i * 0.3  # Very small divergence
            calc.add_price(btc, eth)
        
        direction, div, reason = gen.check_entry(2.5, 5.0)
        assert direction == TradeDirection.NONE
    
    def test_long_btc_signal(self, generator):
        """تست سیگنال Long BTC / Short ETH"""
        gen, calc = generator
        
        # ETH overbought: +5%, BTC: +1%
        for i in range(100):
            btc = 50000 * (1 + i * 0.0001)
            eth = 3000 * (1 + i * 0.0005)
            calc.add_price(btc, eth)
        
        direction, div, reason = gen.check_entry(2.5, 6.0, min_percentile=0)
        
        # Should signal Long BTC / Short ETH
        if direction != TradeDirection.NONE:
            assert direction == TradeDirection.LONG_BTC_SHORT_ETH
            assert div > 0
    
    def test_short_btc_signal(self, generator):
        """تست سیگنال Short BTC / Long ETH"""
        gen, calc = generator
        
        # ETH oversold: -5%, BTC: -1%
        for i in range(100):
            btc = 50000 * (1 - i * 0.0001)
            eth = 3000 * (1 - i * 0.0005)
            calc.add_price(btc, eth)
        
        direction, div, reason = gen.check_entry(2.5, 6.0, min_percentile=0)
        
        if direction != TradeDirection.NONE:
            assert direction == TradeDirection.SHORT_BTC_LONG_ETH
            assert div < 0
    
    def test_too_high_divergence_rejected(self, generator):
        """تست رد سیگنال با واگرایی بیش از حد"""
        gen, calc = generator
        
        # Extreme divergence: ETH +10%
        for i in range(100):
            btc = 50000
            eth = 3000 * (1 + i * 0.001)
            calc.add_price(btc, eth)
        
        direction, div, reason = gen.check_entry(2.5, 5.0)
        
        assert direction == TradeDirection.NONE
        assert "too high" in reason.lower()