"""
📁 execution/engine.py
موتور اجرای سفارشات
"""

import asyncio
from typing import Tuple, Dict, Any, Optional
from datetime import datetime
import structlog

from config.settings import get_settings
from config.constants import OrderType, OrderStatus, X18
from api.gateway import GatewayClient
from api.subscription import SubscriptionClient
from execution.orders import OrderManager, Order


class ExecutionEngine:
    """موتور اجرای هوشمند"""
    
    def __init__(
        self,
        gateway: GatewayClient,
        subscription: SubscriptionClient
    ):
        self.settings = get_settings()
        self.gateway = gateway
        self.subscription = subscription
        self.logger = structlog.get_logger("ExecutionEngine")
        
        # Order manager
        self.orders = OrderManager()
        
        # Setup subscription handler
        subscription.on("order_update", self._on_order_update)
        
        # Execution settings
        self.use_ioc = self.settings.risk.use_ioc_orders
        self.max_slippage = self.settings.risk.max_slippage_pct
        self.order_timeout = 5.0  # seconds
    
    async def _on_order_update(self, data: dict):
        """Handler آپدیت سفارش"""
        digest = data.get("digest")
        reason = data.get("reason")
        remaining = data.get("amount", "0")
        
        if digest:
            self.orders.update_order(digest, reason, remaining)
    
    async def execute_pair_trade(
        self,
        btc_is_long: bool,
        size_usd: float,
        btc_price: float,
        eth_price: float
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """
        اجرای ترید جفتی
        
        Returns:
            Tuple[success, message, details]
        """
        btc_id = self.settings.nado.btc_product_id
        eth_id = self.settings.nado.eth_product_id
        
        half_size = size_usd / 2
        
        # Calculate amounts in x18
        btc_amount = int((half_size / btc_price) * X18)
        eth_amount = int((half_size / eth_price) * X18)
        
        # Calculate prices with slippage
        btc_price_x18 = self._calculate_order_price(btc_price, btc_is_long)
        eth_price_x18 = self._calculate_order_price(eth_price, not btc_is_long)
        
        self.logger.info(
            "Executing pair trade",
            btc_side="LONG" if btc_is_long else "SHORT",
            eth_side="SHORT" if btc_is_long else "LONG",
            size_usd=f"${size_usd:.2f}"
        )
        
        try:
            # Execute both orders in parallel
            btc_task = asyncio.create_task(
                self._place_order(
                    product_id=btc_id,
                    amount=btc_amount if btc_is_long else -btc_amount,
                    price=btc_price_x18,
                    side="BTC"
                )
            )
            
            eth_task = asyncio.create_task(
                self._place_order(
                    product_id=eth_id,
                    amount=eth_amount if not btc_is_long else -eth_amount,
                    price=eth_price_x18,
                    side="ETH"
                )
            )
            
            # Wait for both with timeout
            results = await asyncio.wait_for(
                asyncio.gather(btc_task, eth_task, return_exceptions=True),
                timeout=self.order_timeout * 2
            )
            
            btc_result, eth_result = results
            
            # Check results
            btc_success = self._is_order_success(btc_result)
            eth_success = self._is_order_success(eth_result)
            
            if btc_success and eth_success:
                return True, "Both orders filled", {
                    "btc_digest": btc_result.get("digest") if isinstance(btc_result, dict) else None,
                    "eth_digest": eth_result.get("digest") if isinstance(eth_result, dict) else None,
                    "btc_result": btc_result,
                    "eth_result": eth_result
                }
            
            # Handle partial execution - rollback
            if btc_success and not eth_success:
                self.logger.warning("ETH order failed, rolling back BTC")
                await self._rollback_order(btc_id, btc_amount, btc_is_long, btc_price_x18)
                return False, f"ETH failed: {eth_result}", {}
            
            if eth_success and not btc_success:
                self.logger.warning("BTC order failed, rolling back ETH")
                await self._rollback_order(eth_id, eth_amount, not btc_is_long, eth_price_x18)
                return False, f"BTC failed: {btc_result}", {}
            
            return False, f"Both orders failed: BTC={btc_result}, ETH={eth_result}", {}
            
        except asyncio.TimeoutError:
            self.logger.error("Order execution timeout")
            return False, "Timeout", {}
        except Exception as e:
            self.logger.error("Execution error", error=str(e))
            return False, str(e), {}
    
    async def close_pair_position(
        self,
        btc_size: float,
        eth_size: float,
        btc_is_long: bool
    ) -> bool:
        """بستن پوزیشن جفتی"""
        btc_id = self.settings.nado.btc_product_id
        eth_id = self.settings.nado.eth_product_id
        
        # Convert to x18
        btc_amount = int(btc_size * X18)
        eth_amount = int(eth_size * X18)
        
        self.logger.info("Closing pair position")
        
        try:
            # Close with reduce_only
            btc_task = asyncio.create_task(
                self._place_order(
                    product_id=btc_id,
                    amount=-btc_amount if btc_is_long else btc_amount,
                    price=0,  # Market order
                    side="BTC_CLOSE",
                    reduce_only=True
                )
            )
            
            eth_task = asyncio.create_task(
                self._place_order(
                    product_id=eth_id,
                    amount=eth_amount if btc_is_long else -eth_amount,
                    price=0,
                    side="ETH_CLOSE",
                    reduce_only=True
                )
            )
            
            results = await asyncio.gather(btc_task, eth_task, return_exceptions=True)
            
            btc_ok = self._is_order_success(results[0])
            eth_ok = self._is_order_success(results[1])
            
            if btc_ok and eth_ok:
                self.logger.info("Position closed successfully")
                return True
            else:
                self.logger.error(
                    "Failed to close position",
                    btc_result=results[0],
                    eth_result=results[1]
                )
                return False
                
        except Exception as e:
            self.logger.error("Close position error", error=str(e))
            return False
    
    async def _place_order(
        self,
        product_id: int,
        amount: int,
        price: int,
        side: str,
        reduce_only: bool = False
    ) -> Dict[str, Any]:
        """ثبت یک سفارش"""
        order_type = OrderType.IOC if self.use_ioc else OrderType.DEFAULT
        
        result = await self.gateway.place_order(
            product_id=product_id,
            amount=amount,
            price=price,
            order_type=order_type,
            reduce_only=reduce_only
        )
        
        self.logger.debug(
            "Order placed",
            side=side,
            product_id=product_id,
            amount=amount,
            result=result
        )
        
        return result
    
    async def _rollback_order(
        self,
        product_id: int,
        amount: int,
        was_long: bool,
        price: int
    ):
        """برگرداندن سفارش (close position)"""
        try:
            await self._place_order(
                product_id=product_id,
                amount=-amount if was_long else amount,
                price=price,
                side="ROLLBACK",
                reduce_only=True
            )
        except Exception as e:
            self.logger.error("Rollback failed", error=str(e))
    
    def _calculate_order_price(self, current_price: float, is_buy: bool) -> int:
        """محاسبه قیمت سفارش با slippage"""
        slippage = self.max_slippage / 100
        
        if is_buy:
            price = current_price * (1 + slippage)
        else:
            price = current_price * (1 - slippage)
        
        return int(price * X18)
    
    def _is_order_success(self, result: Any) -> bool:
        """چک موفقیت سفارش"""
        if isinstance(result, Exception):
            return False
        if isinstance(result, dict):
            status = result.get("status", "").lower()
            return status in ["success", "filled", "ok"]
        return False