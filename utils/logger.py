"""
📁 utils/logger.py
تنظیم لاگینگ ساختاریافته
"""

import sys
import logging
from typing import Optional
from datetime import datetime
from pathlib import Path

import structlog
from structlog.types import Processor

from config.settings import get_settings


def setup_logging(log_file: Optional[str] = None):
    """تنظیم لاگینگ"""
    settings = get_settings()
    
    # Determine log level
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
    
    # Create logs directory
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    
    # Log file path
    if log_file is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = log_dir / f"bot_{timestamp}.log"
    
    # Configure standard logging
    logging.basicConfig(
        level=log_level,
        format="%(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file)
        ]
    )
    
    # Shared processors
    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="ISO"),
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]
    
    # Development vs Production processors
    if settings.debug:
        # Development: Pretty console output
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(
                colors=True,
                exception_formatter=structlog.dev.rich_traceback
            )
        ]
    else:
        # Production: JSON output
        processors = shared_processors + [
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer()
        ]
    
    # Configure structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    # Suppress noisy loggers
    logging.getLogger("websockets").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


class BotLogger:
    """لاگر با context های اضافی برای ربات"""
    
    def __init__(self, name: str):
        self._logger = structlog.get_logger(name)
        self._trade_count = 0
    
    def bind(self, **kwargs) -> "BotLogger":
        """اضافه کردن context"""
        self._logger = self._logger.bind(**kwargs)
        return self
    
    def trade_opened(
        self,
        position_id: str,
        direction: str,
        size: float,
        divergence: float,
        btc_price: float,
        eth_price: float
    ):
        """لاگ باز کردن ترید"""
        self._trade_count += 1
        self._logger.info(
            "🎯 Trade Opened",
            trade_number=self._trade_count,
            position_id=position_id,
            direction=direction,
            size_usd=f"${size:.2f}",
            divergence=f"{divergence:+.2f}%",
            btc_price=f"${btc_price:,.2f}",
            eth_price=f"${eth_price:,.2f}"
        )
    
    def trade_closed(
        self,
        position_id: str,
        pnl: float,
        pnl_pct: float,
        reason: str,
        hold_time_min: float
    ):
        """لاگ بستن ترید"""
        emoji = "✅" if pnl >= 0 else "❌"
        self._logger.info(
            f"{emoji} Trade Closed",
            position_id=position_id,
            pnl=f"${pnl:+.2f}",
            pnl_pct=f"{pnl_pct:+.2f}%",
            reason=reason,
            hold_time=f"{hold_time_min:.1f}min"
        )
    
    def risk_alert(self, alert_type: str, message: str, **kwargs):
        """لاگ هشدار ریسک"""
        self._logger.warning(
            f"⚠️ Risk Alert: {alert_type}",
            message=message,
            **kwargs
        )
    
    def order_executed(
        self,
        product: str,
        side: str,
        size: float,
        price: float,
        order_id: str
    ):
        """لاگ اجرای سفارش"""
        self._logger.info(
            "📝 Order Executed",
            product=product,
            side=side,
            size=size,
            price=f"${price:,.2f}",
            order_id=order_id
        )
    
    def error(self, message: str, **kwargs):
        """لاگ خطا"""
        self._logger.error(f"❌ {message}", **kwargs)
    
    def info(self, message: str, **kwargs):
        """لاگ اطلاعات"""
        self._logger.info(message, **kwargs)
    
    def debug(self, message: str, **kwargs):
        """لاگ دیباگ"""
        self._logger.debug(message, **kwargs)
    
    def warning(self, message: str, **kwargs):
        """لاگ هشدار"""
        self._logger.warning(f"⚠️ {message}", **kwargs)