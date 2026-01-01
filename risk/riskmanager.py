"""
📁 risk/manager.py
مدیریت ریسک اصلی
"""

import asyncio
from typing import Tuple, List, Optional
from datetime import datetime
import structlog

from config.settings import get_settings, RiskSettings
from config.constants import TradeDirection, ExitReason
from api.archive import ArchiveClient
from api.subscription import SubscriptionClient
from risk.correlation import CorrelationCalculator
from risk.funding import FundingAnalyzer
from models.position import Position, PriceData


class RiskManager:
    """مدیریت ریسک هوشمند"""
    
    def __init__(
        self,
        archive_client: ArchiveClient,
        subscription_client: SubscriptionClient
    ):
        self.settings = get_settings()
        self.risk_config = self.settings.risk
        self.archive = archive_client
        self.subscription = subscription_client
        self.logger = structlog.get_logger("RiskManager")
        
        # Sub-components
        self.correlation = CorrelationCalculator()
        self.funding = FundingAnalyzer(subscription_client)
        
        # State
        self._is_initialized = False
        self.alerts: List[str] = []
    
    async def initialize(self):
        """راه‌اندازی اولیه"""
        self.logger.info("Initializing Risk Manager...")
        
        # Fetch historical data for correlation
        btc_id = self.settings.nado.btc_product_id
        eth_id = self.settings.nado.eth_product_id
        
        btc_candles = await self.archive.get_candlesticks(btc_id, 300, 288)
        eth_candles = await self.archive.get_candlesticks(eth_id, 300, 288)
        
        self.correlation.update_from_candles(btc_candles, eth_candles)
        
        # Setup subscription handlers
        self.subscription.on("funding_rate", self._on_funding_update)
        self.subscription.on("liquidation", self._on_liquidation)
        
        self._is_initialized = True
        self.logger.info(
            "Risk Manager initialized",
            correlation=f"{self.correlation.current:.2%}"
        )
    
    async def _on_funding_update(self, data: dict):
        """Handler آپدیت funding"""
        self.funding.update(data)
    
    async def _on_liquidation(self, data: dict):
        """Handler لیکوییدیشن"""
        self.logger.warning("Liquidation detected", data=data)
        self.alerts.append(f"Liquidation: {data}")
    
    def check_entry_conditions(
        self,
        divergence: float,
        direction: TradeDirection
    ) -> Tuple[bool, List[str]]:
        """
        بررسی شرایط ورود
        Returns: (can_enter, warnings)
        """
        warnings = []
        can_enter = True
        
        # 1. Correlation check
        min_corr = self.risk_config.min_correlation_24h
        if self.correlation.current < min_corr:
            warnings.append(
                f"❌ Low correlation: {self.correlation.current:.2%} < {min_corr:.2%}"
            )
            can_enter = False
        
        # 2. Divergence safety
        max_div = self.risk_config.max_divergence_expansion
        if abs(divergence) > max_div:
            warnings.append(
                f"❌ Divergence too high: {abs(divergence):.2f}% > {max_div}%"
            )
            can_enter = False
        
        # 3. Funding check
        if self.risk_config.funding_check_before_entry:
            net_funding = self.funding.calculate_net_funding(direction)
            max_negative = self.risk_config.max_negative_funding_8h
            
            if net_funding < -max_negative:
                warnings.append(
                    f"⚠️ High negative funding: {net_funding:.4f}% (8h)"
                )
                # Warning only, don't block
        
        return can_enter, warnings
    
    def calculate_position_size(
        self,
        divergence: float,
        base_size: float
    ) -> float:
        """محاسبه سایز پوزیشن با توجه به ریسک"""
        multiplier = 1.0
        
        # Reduce if correlation is lower
        if self.correlation.current < 0.9:
            multiplier *= (self.correlation.current / 0.9)
        
        # Reduce if divergence is high
        if abs(divergence) > 3.5:
            multiplier *= 0.7
        elif abs(divergence) > 4.0:
            multiplier *= 0.5
        
        # Reduce if funding is unfavorable
        btc_rate = self.funding.btc_rate
        eth_rate = self.funding.eth_rate
        if abs(btc_rate) > 0.05 or abs(eth_rate) > 0.05:
            multiplier *= 0.9
        
        return max(50, base_size * multiplier)
    
    def get_dynamic_stop_loss(self, entry_divergence: float) -> float:
        """محاسبه Stop Loss داینامیک"""
        base_sl = self.risk_config.hard_stop_loss_pct
        
        # Tighter if entered at high divergence
        if abs(entry_divergence) > 4.0:
            base_sl = min(base_sl, 2.5)
        
        # Wider if correlation is high
        if self.correlation.current > 0.95:
            base_sl *= 1.2
        
        return base_sl
    
    def should_emergency_exit(
        self,
        position: Position,
        current_divergence: float,
        current_pnl_pct: float
    ) -> Tuple[bool, Optional[ExitReason], str]:
        """
        بررسی خروج اضطراری
        Returns: (should_exit, reason, message)
        """
        entry_div = position.entry_divergence
        
        # Divergence expansion
        if entry_div > 0:  # Long BTC, Short ETH
            if current_divergence > entry_div + 3.0:
                return True, ExitReason.EMERGENCY, \
                    f"Divergence expanded: {entry_div:.1f}% → {current_divergence:.1f}%"
        else:  # Short BTC, Long ETH
            if current_divergence < entry_div - 3.0:
                return True, ExitReason.EMERGENCY, \
                    f"Divergence expanded: {entry_div:.1f}% → {current_divergence:.1f}%"
        
        # Hard stop loss
        if current_pnl_pct <= -self.risk_config.hard_stop_loss_pct:
            return True, ExitReason.STOP_LOSS, \
                f"Hard stop loss: {current_pnl_pct:.2f}%"
        
        # Correlation collapse
        if self.correlation.current < 0.5:
            return True, ExitReason.CORRELATION_BREAKDOWN, \
                f"Correlation collapsed: {self.correlation.current:.2%}"
        
        # Trailing stop
        if position.update_trailing_stop(current_pnl_pct):
            return True, ExitReason.TRAILING_STOP, \
                f"Trailing stop: {current_pnl_pct:.2f}%"
        
        return False, None, ""
    
    async def update_correlation(self):
        """آپدیت همبستگی (فراخوانی دوره‌ای)"""
        btc_id = self.settings.nado.btc_product_id
        eth_id = self.settings.nado.eth_product_id
        
        btc_candles = await self.archive.get_candlesticks(btc_id, 300, 100)
        eth_candles = await self.archive.get_candlesticks(eth_id, 300, 100)
        
        self.correlation.update_from_candles(btc_candles, eth_candles)
        
        self.logger.debug(
            "Correlation updated",
            value=f"{self.correlation.current:.2%}"
        )
    
    def get_status(self) -> dict:
        """گزارش وضعیت ریسک"""
        return {
            "correlation": self.correlation.current,
            "btc_funding": self.funding.btc_rate,
            "eth_funding": self.funding.eth_rate,
            "alerts_count": len(self.alerts),
            "is_initialized": self._is_initialized
        }