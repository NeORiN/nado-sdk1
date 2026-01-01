"""
📁 tests/test_risk.py
تست‌های Risk Management
"""

import pytest
from datetime import datetime

from risk.correlation import CorrelationCalculator
from risk.funding import FundingAnalyzer
from config.constants import TradeDirection


class TestCorrelationCalculator:
    """تست‌های محاسبه همبستگی"""
    
    @pytest.fixture
    def calculator(self):
        return CorrelationCalculator(max_samples=1000)
    
    def test_perfect_correlation(self, calculator):
        """تست همبستگی کامل"""
        for i in range(100):
            btc = 50000 + i * 100
            eth = 3000 + i * 6  # Same % change
            calculator.add_price(btc, eth)
        
        # Perfect positive correlation
        assert calculator.current > 0.95
    
    def test_negative_correlation(self, calculator):
        """تست همبستگی منفی"""
        for i in range(100):
            btc = 50000 + i * 100
            eth = 3000 - i * 6  # Opposite direction
            calculator.add_price(btc, eth)
        
        assert calculator.current < -0.9
    
    def test_no_correlation(self, calculator):
        """تست بدون همبستگی"""
        import random
        random.seed(42)
        
        for i in range(200):
            btc = 50000 + i * 50
            eth = 3000 + random.uniform(-50, 50)  # Random noise
            calculator.add_price(btc, eth)
        
        # Low correlation
        assert abs(calculator.current) < 0.5
    
    def test_is_healthy(self, calculator):
        """تست تشخیص سلامت همبستگی"""
        # Add highly correlated data
        for i in range(100):
            calculator.add_price(50000 + i * 100, 3000 + i * 6)
        
        assert calculator.is_correlation_healthy(min_threshold=0.7)
    
    def test_volatility_calculation(self, calculator):
        """تست محاسبه volatility"""
        for i in range(100):
            btc = 50000 + i * 100
            eth = 3000 + i * 6
            calculator.add_price(btc, eth)
        
        assert calculator.btc_volatility > 0
        assert calculator.eth_volatility > 0


class TestFundingAnalyzer:
    """تست‌های تحلیل Funding"""
    
    @pytest.fixture
    def analyzer(self):
        return FundingAnalyzer(subscription_client=None)
    
    def test_net_funding_long_btc(self, analyzer):
        """تست محاسبه net funding برای Long BTC"""
        # Positive funding = longs pay shorts
        analyzer._btc_rate = 0.001  # 0.1% hourly
        analyzer._eth_rate = 0.0005  # 0.05% hourly
        
        # Long BTC / Short ETH
        # We PAY BTC funding, RECEIVE ETH funding
        net = analyzer.calculate_net_funding(TradeDirection.LONG_BTC_SHORT_ETH)
        
        # Net = -0.1% + 0.05% = -0.05% hourly = -0.4% 8h
        assert net < 0
    
    def test_net_funding_short_btc(self, analyzer):
        """تست محاسبه net funding برای Short BTC"""
        analyzer._btc_rate = 0.001
        analyzer._eth_rate = 0.0005
        
        # Short BTC / Long ETH
        # We RECEIVE BTC funding, PAY ETH funding
        net = analyzer.calculate_net_funding(TradeDirection.SHORT_BTC_LONG_ETH)
        
        # Net = +0.1% - 0.05% = +0.05% hourly = +0.4% 8h
        assert net > 0
    
    def test_favorable_funding(self, analyzer):
        """تست تشخیص funding مناسب"""
        # Negative funding = shorts pay longs
        analyzer._btc_rate = -0.001
        analyzer._eth_rate = 0.0
        
        # Long BTC is favorable (we receive)
        assert analyzer.is_funding_favorable(
            TradeDirection.LONG_BTC_SHORT_ETH,
            threshold=-0.1
        )
    
    def test_estimate_daily_cost(self, analyzer):
        """تست تخمین هزینه روزانه"""
        analyzer._btc_rate = 0.0001  # 0.01% hourly
        analyzer._eth_rate = 0.0001
        
        # Net is 0 for this case
        cost = analyzer.estimate_daily_cost(
            TradeDirection.LONG_BTC_SHORT_ETH,
            position_size=1000
        )
        
        # Should be close to 0
        assert abs(cost) < 1