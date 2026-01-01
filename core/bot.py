"""
📁 core/bot.py
ربات اصلی
"""

import asyncio
import uuid
from typing import Optional
from datetime import datetime
import structlog

from config.settings import get_settings
from config.constants import TradeDirection, PositionStatus, ExitReason
from api.archive import ArchiveClient
from api.subscription import SubscriptionClient
from api.gateway import GatewayClient
from strategy.divergence import DivergenceCalculator
from strategy.signals import SignalGenerator
from risk.manager import RiskManager
from execution.engine import ExecutionEngine
from models.position import Position, PriceData, PositionLeg
from utils.signing import NadoSigner


class PairsTradingBot:
    """ربات اصلی Pairs Trading"""
    
    def __init__(self):
        self.settings = get_settings()
        self.logger = structlog.get_logger("PairsTradingBot")
        
        # Initialize signer
        self.signer = NadoSigner(self.settings.private_key)
        
        # Initialize API clients
        self.archive = ArchiveClient()
        self.subscription = SubscriptionClient(self.signer)
        self.gateway = GatewayClient(self.signer)
        
        # Initialize components
        self.divergence = DivergenceCalculator()
        self.signals = SignalGenerator(self.divergence)
        self.risk = RiskManager(self.archive, self.subscription)
        self.execution = ExecutionEngine(self.gateway, self.subscription)
        
        # State
        self._is_running = False
        self.current_position: Optional[Position] = None
        self.trade_history: list[Position] = []
    
    async def start(self):
        """شروع ربات"""
        self.logger.info("="*60)
        self.logger.info("🚀 NADO PAIRS TRADING BOT STARTING")
        self.logger.info("="*60)
        
        try:
            # Connect to subscriptions
            await self.subscription.connect()
            await self.subscription.authenticate()
            
            # Subscribe to streams
            await self._setup_subscriptions()
            
            # Initialize risk manager
            await self.risk.initialize()
            
            self._is_running = True
            
            # Start main loops
            await asyncio.gather(
                self._price_update_loop(),
                self._trading_loop(),
                self._risk_monitoring_loop(),
                self._correlation_update_loop()
            )
            
        except KeyboardInterrupt:
            self.logger.info("Shutdown requested")
        except Exception as e:
            self.logger.error("Bot error", error=str(e))
        finally:
            await self.stop()
    
    async def stop(self):
        """توقف ربات"""
        self._is_running = False
        
        # Close position if open
        if self.current_position:
            await self._close_position(ExitReason.SHUTDOWN, "Bot shutdown")
        
        # Close connections
        await self.subscription.close()
        await self.archive.close()
        await self.gateway.close()
        
        # Log final stats
        self._log_final_stats()
        
        self.logger.info("✅ Bot stopped")
    
    async def _setup_subscriptions(self):
        """راه‌اندازی Subscriptions"""
        btc_id = self.settings.nado.btc_product_id
        eth_id = self.settings.nado.eth_product_id
        
        await self.subscription.subscribe_funding_rate(None)
        await self.subscription.subscribe_position_change(None)
        await self.subscription.subscribe_order_update(None)
        await self.subscription.subscribe_liquidation(None)
        await self.subscription.subscribe_book_depth(btc_id)
        await self.subscription.subscribe_book_depth(eth_id)
        await self.subscription.subscribe_trade(btc_id)
        await self.subscription.subscribe_trade(eth_id)
    
    async def _price_update_loop(self):
        """لوپ آپدیت قیمت"""
        while self._is_running:
            try:
                btc_price, eth_price = await self.archive.get_btc_eth_prices()
                self.divergence.add_price(btc_price, eth_price)
            except Exception as e:
                self.logger.error("Price update error", error=str(e))
            
            await asyncio.sleep(2)
    
    async def _trading_loop(self):
        """لوپ اصلی ترید"""
        await asyncio.sleep(10)  # Wait for initial data
        
        while self._is_running:
            try:
                if self.current_position is None:
                    await self._check_entry()
                else:
                    await self._manage_position()
            except Exception as e:
                self.logger.error("Trading loop error", error=str(e))
            
            await asyncio.sleep(5)
    
    async def _risk_monitoring_loop(self):
        """لوپ مانیتورینگ ریسک"""
        while self._is_running:
            try:
                status = self.risk.get_status()
                self.logger.info(
                    "Risk Status",
                    correlation=f"{status['correlation']:.2%}",
                    btc_funding=f"{status['btc_funding']:.4f}%",
                    eth_funding=f"{status['eth_funding']:.4f}%"
                )
                
                # Check emergency exit
                if self.current_position:
                    await self._check_emergency_exit()
                    
            except Exception as e:
                self.logger.error("Risk monitoring error", error=str(e))
            
            await asyncio.sleep(30)
    
    async def _correlation_update_loop(self):
        """لوپ آپدیت همبستگی"""
        interval = self.settings.risk.correlation_check_interval
        
        while self._is_running:
            try:
                await self.risk.update_correlation()
            except Exception as e:
                self.logger.error("Correlation update error", error=str(e))
            
            await asyncio.sleep(interval)
    
    async def _check_entry(self):
        """بررسی فرصت ورود"""
        # Get signal
        direction, divergence, reason = self.signals.check_entry(
            self.settings.trading.divergence_threshold,
            self.settings.trading.divergence_max
        )
        
        if direction == TradeDirection.NONE:
            return
        
        # Risk check
        can_enter, warnings = self.risk.check_entry_conditions(divergence, direction)
        for warning in warnings:
            self.logger.warning(warning)
        
        if not can_enter:
            return
        
        # Calculate size
        base_size = (
            self.settings.trading.total_capital * 
            self.settings.trading.max_position_pct
        )
        size = self.risk.calculate_position_size(divergence, base_size)
        
        # Get prices
        btc_price, eth_price = await self.archive.get_btc_eth_prices()
        
        # Execute
        await self._open_position(direction, size, btc_price, eth_price, divergence)
    
    async def _open_position(
        self,
        direction: TradeDirection,
        size_usd: float,
        btc_price: float,
        eth_price: float,
        divergence: float
    ):
        """باز کردن پوزیشن"""
        self.logger.info(
            "🎯 Opening position",
            direction=direction.value,
            size=f"${size_usd:.0f}",
            divergence=f"{divergence:+.2f}%"
        )
        
        btc_is_long = direction == TradeDirection.LONG_BTC_SHORT_ETH
        
        success, message, details = await self.execution.execute_pair_trade(
            btc_is_long=btc_is_long,
            size_usd=size_usd,
            btc_price=btc_price,
            eth_price=eth_price
        )
        
        if not success:
            self.logger.error("Entry failed", message=message)
            return
        
        # Create position
        half_size = size_usd / 2
        
        self.current_position = Position(
            id=str(uuid.uuid4())[:8],
            direction=direction,
            btc_leg=PositionLeg(
                product_id=self.settings.nado.btc_product_id,
                is_long=btc_is_long,
                entry_price=btc_price,
                size_usd=half_size,
                size_base=half_size / btc_price,
                order_digest=details.get("btc_digest")
            ),
            eth_leg=PositionLeg(
                product_id=self.settings.nado.eth_product_id,
                is_long=not btc_is_long,
                entry_price=eth_price,
                size_usd=half_size,
                size_base=half_size / eth_price,
                order_digest=details.get("eth_digest")
            ),
            entry_divergence=divergence,
            entry_correlation=self.risk.correlation.current,
            stop_loss_pct=self.risk.get_dynamic_stop_loss(divergence),
            take_profit_pct=self.settings.trading.min_profit_pct,
            trailing_stop_pct=self.settings.risk.trailing_stop_pct
        )
        
        self.logger.info("✅ Position opened", position_id=self.current_position.id)
    
    async def _manage_position(self):
        """مدیریت پوزیشن باز"""
        if not self.current_position:
            return
        
        # Get current prices
        btc_price, eth_price = await self.archive.get_btc_eth_prices()
        prices = PriceData(btc_price, eth_price, datetime.now())
        
        # Calculate PnL
        pnl_usd, pnl_pct = self.current_position.calculate_pnl(prices)
        
        # Check take profit
        if pnl_pct >= self.current_position.take_profit_pct:
            current_div = self.divergence.get_divergence()
            entry_div = self.current_position.entry_divergence
            
            # Only exit if divergence is also closing
            if abs(current_div) < abs(entry_div) * 0.5:
                await self._close_position(
                    ExitReason.TAKE_PROFIT,
                    f"PnL: {pnl_pct:+.2f}%"
                )
                return
        
        # Check stop loss
        if pnl_pct <= -self.current_position.stop_loss_pct:
            await self._close_position(
                ExitReason.STOP_LOSS,
                f"PnL: {pnl_pct:+.2f}%"
            )
            return
        
        # Check max hold time
        hold_time = self.current_position.hold_time_minutes
        max_hold = self.settings.trading.max_hold_time_minutes
        
        if hold_time >= max_hold:
            await self._close_position(
                ExitReason.MAX_HOLD_TIME,
                f"Hold time: {hold_time:.0f}min"
            )
    
    async def _check_emergency_exit(self):
        """بررسی خروج اضطراری"""
        if not self.current_position:
            return
        
        # Get data
        btc_price, eth_price = await self.archive.get_btc_eth_prices()
        prices = PriceData(btc_price, eth_price, datetime.now())
        current_div = self.divergence.get_divergence()
        _, pnl_pct = self.current_position.calculate_pnl(prices)
        
        # Check
        should_exit, reason, message = self.risk.should_emergency_exit(
            self.current_position,
            current_div,
            pnl_pct
        )
        
        if should_exit:
            self.logger.warning(f"🚨 Emergency exit: {message}")
            await self._close_position(reason, message)
    
    async def _close_position(self, reason: ExitReason, message: str):
        """بستن پوزیشن"""
        if not self.current_position:
            return
        
        self.logger.info(f"🔒 Closing position: {message}")
        
        # Get final prices
        btc_price, eth_price = await self.archive.get_btc_eth_prices()
        prices = PriceData(btc_price, eth_price, datetime.now())
        
        # Execute close
        success = await self.execution.close_pair_position(
            btc_size=self.current_position.btc_leg.size_base,
            eth_size=self.current_position.eth_leg.size_base,
            btc_is_long=self.current_position.btc_leg.is_long
        )
        
        # Update position
        pnl_usd, pnl_pct = self.current_position.calculate_pnl(prices)
        
        self.current_position.status = PositionStatus.CLOSED
        self.current_position.exit_time = datetime.now()
        self.current_position.exit_reason = reason
        self.current_position.exit_divergence = self.divergence.get_divergence()
        self.current_position.final_pnl = pnl_usd
        self.current_position.final_pnl_pct = pnl_pct
        
        # Log
        emoji = "✅" if pnl_pct > 0 else "❌"
        self.logger.info(
            f"{emoji} Position closed",
            position_id=self.current_position.id,
            pnl=f"${pnl_usd:+.2f}",
            pnl_pct=f"{pnl_pct:+.2f}%",
            hold_time=f"{self.current_position.hold_time_minutes:.0f}min",
            reason=reason.value
        )
        
        # Save to history
        self.trade_history.append(self.current_position)
        self.current_position = None
    
    def _log_final_stats(self):
        """لاگ آمار نهایی"""
        if not self.trade_history:
            self.logger.info("No trades executed")
            return
        
        total_trades = len(self.trade_history)
        winning_trades = sum(1 for t in self.trade_history if t.final_pnl_pct > 0)
        total_pnl = sum(t.final_pnl or 0 for t in self.trade_history)
        
        win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
        
        self.logger.info("="*60)
        self.logger.info("📊 FINAL STATISTICS")
        self.logger.info(f"   Total Trades: {total_trades}")
        self.logger.info(f"   Win Rate: {win_rate:.1f}%")
        self.logger.info(f"   Total PnL: ${total_pnl:+.2f}")
        self.logger.info("="*60)