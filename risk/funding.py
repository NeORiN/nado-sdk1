"""
📁 risk/funding.py
تحلیل Funding Rate
"""

from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from collections import deque
import structlog

from config.settings import get_settings
from config.constants import TradeDirection
from api.subscription import SubscriptionClient


class FundingAnalyzer:
    """تحلیل‌گر Funding Rate"""
    
    def __init__(self, subscription_client: Optional[SubscriptionClient] = None):
        self.settings = get_settings()
        self.subscription = subscription_client
        self.logger = structlog.get_logger("FundingAnalyzer")
        
        # Current rates (hourly, as decimal)
        self._btc_rate: float = 0.0
        self._eth_rate: float = 0.0
        
        # Historical rates
        self._btc_history: deque = deque(maxlen=24)  # 24 hours
        self._eth_history: deque = deque(maxlen=24)
        
        # Last update
        self._last_update: Optional[datetime] = None
    
    @property
    def btc_rate(self) -> float:
        """Funding rate BTC (hourly %)"""
        return self._btc_rate * 100
    
    @property
    def eth_rate(self) -> float:
        """Funding rate ETH (hourly %)"""
        return self._eth_rate * 100
    
    @property
    def btc_rate_8h(self) -> float:
        """Funding rate BTC (8h %)"""
        return self._btc_rate * 100 * 8
    
    @property
    def eth_rate_8h(self) -> float:
        """Funding rate ETH (8h %)"""
        return self._eth_rate * 100 * 8
    
    def update(self, data: Dict[str, Any]):
        """آپدیت از subscription event"""
        product_id = data.get("product_id")
        rate_x18 = data.get("funding_rate_x18", "0")
        
        # Convert from x18 to decimal
        rate = float(rate_x18) / 1e18
        
        btc_id = self.settings.nado.btc_product_id
        eth_id = self.settings.nado.eth_product_id
        
        if product_id == btc_id:
            self._btc_rate = rate
            self._btc_history.append({
                "rate": rate,
                "timestamp": datetime.now()
            })
        elif product_id == eth_id:
            self._eth_rate = rate
            self._eth_history.append({
                "rate": rate,
                "timestamp": datetime.now()
            })
        
        self._last_update = datetime.now()
    
    def update_from_archive(self, btc_rate: float, eth_rate: float):
        """آپدیت از archive API"""
        self._btc_rate = btc_rate
        self._eth_rate = eth_rate
        self._last_update = datetime.now()
    
    def calculate_net_funding(self, direction: TradeDirection) -> float:
        """
        محاسبه net funding برای یک پوزیشن
        Returns: net funding rate per 8h (%)
        
        Positive = we receive funding
        Negative = we pay funding
        """
        if direction == TradeDirection.LONG_BTC_SHORT_ETH:
            # Long BTC: اگر rate مثبت باشه، ما می‌پردازیم
            # Short ETH: اگر rate مثبت باشه، ما دریافت می‌کنیم
            btc_impact = -self._btc_rate  # Long pays positive funding
            eth_impact = self._eth_rate   # Short receives positive funding
        elif direction == TradeDirection.SHORT_BTC_LONG_ETH:
            btc_impact = self._btc_rate   # Short receives positive funding
            eth_impact = -self._eth_rate  # Long pays positive funding
        else:
            return 0.0
        
        # Net hourly funding
        net_hourly = btc_impact + eth_impact
        
        # Convert to 8h percentage
        return net_hourly * 100 * 8
    
    def is_funding_favorable(
        self,
        direction: TradeDirection,
        threshold: float = -0.1  # Maximum acceptable 8h payment
    ) -> bool:
        """آیا funding برای این جهت مناسب است؟"""
        net = self.calculate_net_funding(direction)
        return net >= threshold
    
    def get_average_funding_24h(self) -> Dict[str, float]:
        """میانگین funding در 24 ساعت گذشته"""
        btc_avg = 0.0
        eth_avg = 0.0
        
        if self._btc_history:
            btc_avg = sum(h["rate"] for h in self._btc_history) / len(self._btc_history)
        if self._eth_history:
            eth_avg = sum(h["rate"] for h in self._eth_history) / len(self._eth_history)
        
        return {
            "btc_24h": btc_avg * 100 * 24,
            "eth_24h": eth_avg * 100 * 24
        }
    
    def estimate_daily_cost(
        self,
        direction: TradeDirection,
        position_size: float
    ) -> float:
        """
        تخمین هزینه/درآمد روزانه funding
        
        Args:
            position_size: سایز پوزیشن به دلار
        
        Returns:
            هزینه روزانه (منفی = پرداخت، مثبت = دریافت)
        """
        net_8h = self.calculate_net_funding(direction)
        daily_rate = net_8h * 3  # 3 funding periods per day
        return position_size * (daily_rate / 100)
    
    def get_status(self) -> Dict[str, Any]:
        """وضعیت کامل funding"""
        return {
            "btc_rate_hourly": self.btc_rate,
            "eth_rate_hourly": self.eth_rate,
            "btc_rate_8h": self.btc_rate_8h,
            "eth_rate_8h": self.eth_rate_8h,
            "net_long_btc_short_eth_8h": self.calculate_net_funding(
                TradeDirection.LONG_BTC_SHORT_ETH
            ),
            "net_short_btc_long_eth_8h": self.calculate_net_funding(
                TradeDirection.SHORT_BTC_LONG_ETH
            ),
            "last_update": self._last_update.isoformat() if self._last_update else None
        }