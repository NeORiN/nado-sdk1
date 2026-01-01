from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
from functools import lru_cache


class RiskSettings(BaseSettings):
    """تنظیمات ریسک"""
    
    max_divergence_expansion: float = Field(5.0, description="حداکثر گسترش واگرایی")
    hard_stop_loss_pct: float = Field(4.0, description="استاپ لاس سخت")
    trailing_stop_pct: float = Field(1.5, description="تریلینگ استاپ")
    max_negative_funding_8h: float = Field(0.1, description="حداکثر فاندینگ منفی")
    min_correlation_24h: float = Field(0.75, description="حداقل همبستگی")
    correlation_check_interval: int = Field(300, description="فاصله چک همبستگی")
    use_ioc_orders: bool = Field(True, description="استفاده از IOC")
    max_slippage_pct: float = Field(0.1, description="حداکثر اسلیپیج")
    

class TradingSettings(BaseSettings):
    """تنظیمات ترید"""
    
    total_capital: float = Field(1000.0, description="سرمایه کل")
    max_position_pct: float = Field(0.25, description="حداکثر درصد پوزیشن")
    leverage: int = Field(4, description="اهرم")
    divergence_threshold: float = Field(2.5, description="آستانه واگرایی")
    divergence_max: float = Field(5.0, description="حداکثر واگرایی")
    min_profit_pct: float = Field(0.3, description="حداقل سود")
    max_hold_time_minutes: int = Field(240, description="حداکثر زمان نگهداری")
    

class NadoSettings(BaseSettings):
    """تنظیمات API نادو"""
    
    btc_product_id: int = Field(1, description="Product ID بیتکوین")
    eth_product_id: int = Field(2, description="Product ID اتریوم")
    quote_product_id: int = Field(0, description="Product ID USDT")
    subaccount_name: str = Field("default", description="نام ساب‌اکانت")
    
    # Endpoints
    gateway_ws: str = Field("wss://gateway.test.nado.xyz/v1/ws")
    gateway_rest: str = Field("https://gateway.test.nado.xyz/v1")
    subscription_ws: str = Field("wss://gateway.test.nado.xyz/v1/subscribe")
    archive_rest: str = Field("https://archive.test.nado.xyz/v1")
    

class Settings(BaseSettings):
    """تنظیمات کلی"""
    
    # API Keys
    private_key: str = Field(..., env="PRIVATE_KEY")
    
    # Telegram (Optional)
    telegram_bot_token: Optional[str] = Field(None, env="TELEGRAM_BOT_TOKEN")
    telegram_chat_id: Optional[str] = Field(None, env="TELEGRAM_CHAT_ID")
    
    # Sub-settings
    trading: TradingSettings = Field(default_factory=TradingSettings)
    risk: RiskSettings = Field(default_factory=RiskSettings)
    nado: NadoSettings = Field(default_factory=NadoSettings)
    
    # Environment
    env: str = Field("development", env="ENV")
    debug: bool = Field(False, env="DEBUG")
    log_level: str = Field("INFO", env="LOG_LEVEL")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """دریافت تنظیمات (cached)"""
    return Settings()