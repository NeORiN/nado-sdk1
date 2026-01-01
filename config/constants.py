"""
📁 config/constants.py
ثابت‌ها و Enums
"""

from enum import Enum, IntEnum


class TradeDirection(Enum):
    """جهت ترید"""
    LONG_BTC_SHORT_ETH = "long_btc_short_eth"
    SHORT_BTC_LONG_ETH = "short_btc_long_eth"
    NONE = "none"


class OrderType(IntEnum):
    """نوع سفارش"""
    DEFAULT = 0
    IOC = 1      # Immediate-or-Cancel
    FOK = 2      # Fill-or-Kill
    POST_ONLY = 3


class OrderStatus(Enum):
    """وضعیت سفارش"""
    PENDING = "pending"
    PLACED = "placed"
    FILLED = "filled"
    PARTIALLY_FILLED = "partially_filled"
    CANCELLED = "cancelled"
    FAILED = "failed"


class PositionStatus(Enum):
    """وضعیت پوزیشن"""
    OPEN = "open"
    CLOSING = "closing"
    CLOSED = "closed"


class ExitReason(Enum):
    """دلیل خروج"""
    TAKE_PROFIT = "take_profit"
    STOP_LOSS = "stop_loss"
    TRAILING_STOP = "trailing_stop"
    MAX_HOLD_TIME = "max_hold_time"
    EMERGENCY = "emergency"
    CORRELATION_BREAKDOWN = "correlation_breakdown"
    MANUAL = "manual"
    SHUTDOWN = "shutdown"


# Decimal Precision
X18 = 10 ** 18
X6 = 10 ** 6

# Time Constants
SECONDS_PER_HOUR = 3600
SECONDS_PER_DAY = 86400
MS_PER_SECOND = 1000

# Candlestick Granularities
GRANULARITY = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
}