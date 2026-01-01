"""
📁 execution/orders.py
مدیریت سفارشات
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional, List
from enum import Enum
import structlog

from config.constants import OrderStatus, OrderType


@dataclass
class Order:
    """مدل سفارش"""
    digest: str
    product_id: int
    side: str  # "buy" or "sell"
    amount: int
    price: int
    order_type: OrderType
    reduce_only: bool = False
    
    status: OrderStatus = OrderStatus.PENDING
    filled_amount: int = 0
    remaining_amount: int = 0
    
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: Optional[datetime] = None
    filled_at: Optional[datetime] = None
    
    error_message: Optional[str] = None
    
    @property
    def is_filled(self) -> bool:
        return self.status == OrderStatus.FILLED
    
    @property
    def is_cancelled(self) -> bool:
        return self.status == OrderStatus.CANCELLED
    
    @property
    def is_active(self) -> bool:
        return self.status in [OrderStatus.PENDING, OrderStatus.PLACED, OrderStatus.PARTIALLY_FILLED]
    
    @property
    def fill_percentage(self) -> float:
        if self.amount == 0:
            return 0.0
        return (self.filled_amount / self.amount) * 100


class OrderManager:
    """مدیریت کننده سفارشات"""
    
    def __init__(self):
        self.logger = structlog.get_logger("OrderManager")
        self.orders: Dict[str, Order] = {}
        self.order_history: List[Order] = []
    
    def add_order(self, order: Order):
        """اضافه کردن سفارش جدید"""
        self.orders[order.digest] = order
        self.logger.debug(
            "Order added",
            digest=order.digest[:16],
            product_id=order.product_id,
            side=order.side
        )
    
    def update_order(
        self,
        digest: str,
        reason: str,
        remaining_amount: str
    ):
        """آپدیت سفارش"""
        if digest not in self.orders:
            return
        
        order = self.orders[digest]
        order.updated_at = datetime.now()
        order.remaining_amount = int(remaining_amount)
        order.filled_amount = order.amount - order.remaining_amount
        
        if reason == "filled":
            if order.remaining_amount == 0:
                order.status = OrderStatus.FILLED
                order.filled_at = datetime.now()
            else:
                order.status = OrderStatus.PARTIALLY_FILLED
        elif reason == "cancelled":
            order.status = OrderStatus.CANCELLED
        elif reason == "placed":
            order.status = OrderStatus.PLACED
        
        self.logger.debug(
            "Order updated",
            digest=digest[:16],
            status=order.status.value,
            fill_pct=f"{order.fill_percentage:.1f}%"
        )
        
        # Move to history if terminal
        if order.status in [OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.FAILED]:
            self._archive_order(digest)
    
    def cancel_order(self, digest: str):
        """علامت‌گذاری برای کنسل"""
        if digest in self.orders:
            self.orders[digest].status = OrderStatus.CANCELLED
    
    def get_order(self, digest: str) -> Optional[Order]:
        """دریافت سفارش"""
        return self.orders.get(digest)
    
    def get_active_orders(self) -> List[Order]:
        """لیست سفارشات فعال"""
        return [o for o in self.orders.values() if o.is_active]
    
    def get_orders_by_product(self, product_id: int) -> List[Order]:
        """سفارشات یک محصول"""
        return [o for o in self.orders.values() if o.product_id == product_id]
    
    def _archive_order(self, digest: str):
        """انتقال به تاریخچه"""
        if digest in self.orders:
            order = self.orders.pop(digest)
            self.order_history.append(order)
    
    def get_stats(self) -> dict:
        """آمار سفارشات"""
        total = len(self.order_history)
        if total == 0:
            return {"total": 0, "filled": 0, "cancelled": 0, "fill_rate": 0}
        
        filled = sum(1 for o in self.order_history if o.is_filled)
        cancelled = sum(1 for o in self.order_history if o.is_cancelled)
        
        return {
            "total": total,
            "filled": filled,
            "cancelled": cancelled,
            "active": len(self.orders),
            "fill_rate": (filled / total) * 100
        }