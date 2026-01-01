"""
📁 utils/math.py
توابع ریاضی
"""

from typing import List, Tuple, Optional
from decimal import Decimal, ROUND_DOWN
import math

from config.constants import X18, X6


def to_x18(value: float) -> int:
    """تبدیل به x18"""
    return int(Decimal(str(value)) * Decimal(X18))


def from_x18(value: int) -> float:
    """تبدیل از x18"""
    return float(Decimal(value) / Decimal(X18))


def to_x6(value: float) -> int:
    """تبدیل به x6 (برای USDT)"""
    return int(Decimal(str(value)) * Decimal(X6))


def from_x6(value: int) -> float:
    """تبدیل از x6"""
    return float(Decimal(value) / Decimal(X6))


def to_pow_10(value: float, decimals: int) -> int:
    """تبدیل به power of 10"""
    return int(Decimal(str(value)) * Decimal(10 ** decimals))


def from_pow_10(value: int, decimals: int) -> float:
    """تبدیل از power of 10"""
    return float(Decimal(value) / Decimal(10 ** decimals))


def calculate_pct_change(old_value: float, new_value: float) -> float:
    """محاسبه درصد تغییر"""
    if old_value == 0:
        return 0.0
    return ((new_value - old_value) / old_value) * 100


def calculate_returns(prices: List[float]) -> List[float]:
    """محاسبه بازده‌ها از قیمت‌ها"""
    if len(prices) < 2:
        return []
    return [
        (prices[i] - prices[i-1]) / prices[i-1]
        for i in range(1, len(prices))
    ]


def calculate_pearson_correlation(x: List[float], y: List[float]) -> float:
    """محاسبه همبستگی پیرسون"""
    n = min(len(x), len(y))
    if n < 2:
        return 0.0
    
    x = x[:n]
    y = y[:n]
    
    mean_x = sum(x) / n
    mean_y = sum(y) / n
    
    covariance = sum((x[i] - mean_x) * (y[i] - mean_y) for i in range(n))
    
    var_x = sum((xi - mean_x) ** 2 for xi in x)
    var_y = sum((yi - mean_y) ** 2 for yi in y)
    
    std_x = math.sqrt(var_x)
    std_y = math.sqrt(var_y)
    
    if std_x * std_y == 0:
        return 0.0
    
    return covariance / (std_x * std_y)


def calculate_volatility(returns: List[float]) -> float:
    """محاسبه volatility (انحراف معیار)"""
    if len(returns) < 2:
        return 0.0
    
    mean = sum(returns) / len(returns)
    variance = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    return math.sqrt(variance)


def calculate_percentile(value: float, data: List[float]) -> float:
    """محاسبه percentile rank یک مقدار در دیتا"""
    if not data:
        return 50.0
    
    count_below = sum(1 for d in data if d < value)
    return (count_below / len(data)) * 100


def calculate_ema(values: List[float], period: int) -> List[float]:
    """محاسبه Exponential Moving Average"""
    if not values or period <= 0:
        return []
    
    ema = []
    multiplier = 2 / (period + 1)
    
    # First EMA = first value
    ema.append(values[0])
    
    for i in range(1, len(values)):
        new_ema = (values[i] - ema[-1]) * multiplier + ema[-1]
        ema.append(new_ema)
    
    return ema


def calculate_sma(values: List[float], period: int) -> List[float]:
    """محاسبه Simple Moving Average"""
    if not values or period <= 0:
        return []
    
    sma = []
    for i in range(len(values)):
        if i < period - 1:
            sma.append(sum(values[:i+1]) / (i + 1))
        else:
            sma.append(sum(values[i-period+1:i+1]) / period)
    
    return sma


def calculate_bollinger_bands(
    values: List[float],
    period: int = 20,
    std_dev: float = 2.0
) -> Tuple[List[float], List[float], List[float]]:
    """
    محاسبه Bollinger Bands
    Returns: (middle_band, upper_band, lower_band)
    """
    middle = calculate_sma(values, period)
    
    upper = []
    lower = []
    
    for i in range(len(values)):
        if i < period - 1:
            window = values[:i+1]
        else:
            window = values[i-period+1:i+1]
        
        std = calculate_volatility(window) if len(window) > 1 else 0
        upper.append(middle[i] + std_dev * std)
        lower.append(middle[i] - std_dev * std)
    
    return middle, upper, lower


def round_to_tick(value: float, tick_size: float) -> float:
    """گرد کردن به نزدیکترین tick"""
    return round(value / tick_size) * tick_size


def round_down_to_lot(value: float, lot_size: float) -> float:
    """گرد کردن به پایین به نزدیکترین lot"""
    return float(Decimal(str(value)) // Decimal(str(lot_size)) * Decimal(str(lot_size)))


def clamp(value: float, min_val: float, max_val: float) -> float:
    """محدود کردن مقدار بین min و max"""
    return max(min_val, min(max_val, value))


def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """تقسیم امن (بدون خطای تقسیم بر صفر)"""
    if denominator == 0:
        return default
    return numerator / denominator