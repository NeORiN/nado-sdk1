"""
📁 api/archive.py
Archive API Client (داده‌های تاریخی)
"""

from typing import List, Dict, Any, Optional
from datetime import datetime

from api.base import BaseAPIClient
from config.constants import GRANULARITY, X18


class ArchiveClient(BaseAPIClient):
    """کلاینت Archive API نادو"""
    
    @property
    def base_url(self) -> str:
        return self.settings.nado.archive_rest
    
    async def get_funding_rate(self, product_id: int) -> Dict[str, Any]:
        """دریافت Funding Rate یک محصول"""
        payload = {"funding_rate": {"product_id": product_id}}
        return await self._request("POST", self.base_url, json=payload)
    
    async def get_funding_rates(self, product_ids: List[int]) -> Dict[str, Any]:
        """دریافت Funding Rate چند محصول"""
        payload = {"funding_rates": {"product_ids": product_ids}}
        return await self._request("POST", self.base_url, json=payload)
    
    async def get_candlesticks(
        self,
        product_id: int,
        granularity: int = 3600,
        limit: int = 100,
        max_time: Optional[int] = None
    ) -> Dict[str, Any]:
        """دریافت کندل‌استیک‌ها"""
        payload = {
            "candlesticks": {
                "product_id": product_id,
                "granularity": granularity,
                "limit": min(limit, 500)
            }
        }
        if max_time:
            payload["candlesticks"]["max_time"] = max_time
            
        return await self._request("POST", self.base_url, json=payload)
    
    async def get_oracle_prices(self, product_ids: List[int]) -> Dict[str, Any]:
        """دریافت قیمت Oracle"""
        payload = {"oracle_price": {"product_ids": product_ids}}
        return await self._request("POST", self.base_url, json=payload)
    
    async def get_perp_prices(self, product_id: int) -> Dict[str, Any]:
        """دریافت Index و Mark Price"""
        payload = {"price": {"product_id": product_id}}
        return await self._request("POST", self.base_url, json=payload)
    
    async def get_perp_prices_multi(self, product_ids: List[int]) -> Dict[str, Any]:
        """دریافت قیمت چند محصول"""
        payload = {"prices": {"product_ids": product_ids}}
        return await self._request("POST", self.base_url, json=payload)
    
    async def get_market_snapshots(
        self,
        product_ids: List[int],
        granularity: int = 3600,
        count: int = 24,
        max_time: Optional[int] = None
    ) -> Dict[str, Any]:
        """دریافت اسنپ‌شات بازار"""
        payload = {
            "market_snapshots": {
                "interval": {
                    "count": min(count, 100),
                    "granularity": granularity
                },
                "product_ids": product_ids
            }
        }
        if max_time:
            payload["market_snapshots"]["interval"]["max_time"] = max_time
            
        return await self._request("POST", self.base_url, json=payload)
    
    async def get_matches(
        self,
        subaccount: str,
        product_ids: Optional[List[int]] = None,
        limit: int = 100
    ) -> Dict[str, Any]:
        """دریافت تاریخچه معاملات"""
        payload = {
            "matches": {
                "subaccounts": [subaccount],
                "limit": min(limit, 500)
            }
        }
        if product_ids:
            payload["matches"]["product_ids"] = product_ids
            
        return await self._request("POST", self.base_url, json=payload)
    
    # === Helper Methods ===
    
    def parse_price_x18(self, value: str) -> float:
        """تبدیل قیمت x18 به float"""
        return float(value) / X18
    
    async def get_btc_eth_prices(self) -> tuple[float, float]:
        """دریافت سریع قیمت BTC و ETH"""
        btc_id = self.settings.nado.btc_product_id
        eth_id = self.settings.nado.eth_product_id
        
        result = await self.get_perp_prices_multi([btc_id, eth_id])
        
        btc_price = self.parse_price_x18(result[str(btc_id)]["mark_price_x18"])
        eth_price = self.parse_price_x18(result[str(eth_id)]["mark_price_x18"])
        
        return btc_price, eth_price