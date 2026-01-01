"""
📁 tests/test_execution.py
تست‌های Execution
"""

import pytest
from datetime import datetime

from execution.orders import Order, OrderManager
from config.constants import OrderStatus, OrderType


class TestOrderManager:
    """تست‌های مدیریت سفارشات"""
    
    @pytest.fixture
    def manager(self):
        return OrderManager()
    
    @pytest.fixture
    def sample_order(self):
        return Order(
            digest="0x1234567890abcdef",
            product_id=1,
            side="buy",
            amount=1000000000000000000,  # 1 in x18
            price=50000000000000000000000,  # 50000 in x18
            order_type=OrderType.IOC
        )
    
    def test_add_order(self, manager, sample_order):
        """تست اضافه کردن سفارش"""
        manager.add_order(sample_order)
        
        assert sample_order.digest in manager.orders
        assert manager.get_order(sample_order.digest) == sample_order
    
    def test_update_order_filled(self, manager, sample_order):
        """تست آپدیت سفارش به filled"""
        manager.add_order(sample_order)
        
        manager.update_order(
            digest=sample_order.digest,
            reason="filled",
            remaining_amount="0"
        )
        
        # Order should be archived
        assert sample_order.digest not in manager.orders
        assert len(manager.order_history) == 1
        assert manager.order_history[0].status == OrderStatus.FILLED
    
    def test_update_order_partial_fill(self, manager, sample_order):
        """تست آپدیت سفارش با fill جزئی"""
        manager.add_order(sample_order)
        
        manager.update_order(
            digest=sample_order.digest,
            reason="filled",
            remaining_amount="500000000000000000"  # 0.5 remaining
        )
        
        order = manager.get_order(sample_order.digest)
        assert order.status == OrderStatus.PARTIALLY_FILLED
        assert order.fill_percentage == 50.0
    
    def test_update_order_cancelled(self, manager, sample_order):
        """تست کنسل 