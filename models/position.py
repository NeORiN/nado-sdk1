"""
📁 models/position.py
مدل‌های داده پوزیشن
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any

from config.constants import TradeDirection, PositionStatus, ExitReason


@dataclass
class PriceData:
    """داده قیمت"""
    btc_price: float
    eth_price: float
    timestamp: datetime
    btc_mark_price: Optional[float] = None
    eth_mark_price: Optional[float] = None
    btc_index_price: Optional[float] = None
    eth_index_price: Optional[float] = None


@dataclass
class PositionLeg:
    """یک پای پوزیشن (BTC یا ETH)"""
    product_id: int
    is_long: bool
    entry_price: float
    size_usd: float
    size_base: float  # مقدار واقعی (BTC یا ETH)
    order_digest: Optional[str] = None
    
    def calculate_pnl(self, current_price: float) -> float:
        """محاسبه PnL این پا"""
        price_change = (current_price - self.entry_price) / self.entry_price
        if not self.is_long:
            price_change = -price_change
        return self.size_usd * price_change


@dataclass
class Position:
    """پوزیشن کامل (هر دو پا)"""
    
    # شناسایی
    id: str
    direction: TradeDirection
    status: PositionStatus = PositionStatus.OPEN
    
    # پاهای پوزیشن
    btc_leg: Optional[PositionLeg] = None
    eth_leg: Optional[PositionLeg] = None
    
    # زمان
    entry_time: datetime = field(default_factory=datetime.now)
    exit_time: Optional[datetime] = None
    
    # داده ورود
    entry_divergence: float = 0.0
    entry_correlation: float = 0.0
    
    # ریسک
    stop_loss_pct: float = 4.0
    take_profit_pct: float = 0.3
    trailing_stop_pct: Optional[float] = None
    highest_pnl_pct: float = 0.0  # برای trailing stop
    
    # خروج
    exit_reason: Optional[ExitReason] = None
    exit_divergence: Optional[float] = None
    final_pnl: Optional[float] = None
    final_pnl_pct: Optional[float] = None
    
    # متادیتا
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def total_size_usd(self) -> float:
        """سایز کل پوزیشن"""
        btc_size = self.btc_leg.size_usd if self.btc_leg else 0
        eth_size = self.eth_leg.size_usd if self.eth_leg else 0
        return btc_size + eth_size
    
    @property
    def hold_time_minutes(self) -> float:
        """مدت زمان نگهداری"""
        end_time = self.exit_time or datetime.now()
        return (end_time - self.entry_time).total_seconds() / 60
    
    def calculate_pnl(self, prices: PriceData) -> tuple[float, float]:
        """
        محاسبه PnL
        Returns: (pnl_usd, pnl_pct)
        """
        btc_pnl = self.btc_leg.calculate_pnl(prices.btc_price) if self.btc_leg else 0
        eth_pnl = self.eth_leg.calculate_pnl(prices.eth_price) if self.eth_leg else 0
        
        total_pnl = btc_pnl + eth_pnl
        total_size = self.total_size_usd
        
        pnl_pct = (total_pnl / total_size * 100) if total_size > 0 else 0
        
        return total_pnl, pnl_pct
    
    def update_trailing_stop(self, current_pnl_pct: float) -> bool:
        """
        آپدیت trailing stop
        Returns: True if triggered
        """
        if self.trailing_stop_pct is None:
            return False
        
        if current_pnl_pct > self.highest_pnl_pct:
            self.highest_pnl_pct = current_pnl_pct
        
        # اگر از بالاترین سود به اندازه trailing_stop افت کردیم
        if current_pnl_pct < self.highest_pnl_pct - self.trailing_stop_pct:
            return True
        
        return False
    
    def to_dict(self) -> dict:
        """تبدیل به دیکشنری"""
        return {
            "id": self.id,
            "direction": self.direction.value,
            "status": self.status.value,
            "entry_time": self.entry_time.isoformat(),
            "exit_time": self.exit_time.isoformat() if self.exit_time else None,
            "entry_divergence": self.entry_divergence,
            "total_size_usd": self.total_size_usd,
            "hold_time_minutes": self.hold_time_minutes,
            "exit_reason": self.exit_reason.value if self.exit_reason else None,
            "final_pnl": self.final_pnl,
            "final_pnl_pct": self.final_pnl_pct,
        }