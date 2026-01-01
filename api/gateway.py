"""
📁 api/gateway.py
Gateway API Client (اجرای سفارشات)
"""

from typing import Dict, Any, Optional
import structlog

from api.base import BaseAPIClient
from config.constants import OrderType, X18
from utils.signing import NadoSigner


class GatewayClient(BaseAPIClient):
    """کلاینت Gateway API نادو"""
    
    def __init__(self, signer: NadoSigner):
        super().__init__()
        self.signer = signer
        self.logger = structlog.get_logger("GatewayClient")
    
    @property
    def rest_url(self) -> str:
        return self.settings.nado.gateway_rest
    
    @property
    def ws_url(self) -> str:
        return self.settings.nado.gateway_ws
    
    async def place_order(
        self,
        product_id: int,
        amount: int,
        price: int,
        order_type: OrderType = OrderType.DEFAULT,
        reduce_only: bool = False,
        subaccount_name: str = "default"
    ) -> Dict[str, Any]:
        """ثبت سفارش"""
        
        # Sign order
        order, signature = self.signer.sign_order(
            product_id=product_id,
            price_x18=price,
            amount=amount,
            subaccount_name=subaccount_name
        )
        
        # Build appendix
        appendix = self.signer.build_order_appendix(
            order_type=order_type,
            reduce_only=reduce_only,
            is_market=(price == 0)
        )
        order["appendix"] = appendix
        
        # Build request
        payload = {
            "place_order": {
                "product_id": product_id,
                "order": order,
                "signature": signature
            }
        }
        
        result = await self._request(
            "POST",
            f"{self.rest_url}/execute",
            json=payload
        )
        
        self.logger.info(
            "Order placed",
            product_id=product_id,
            amount=amount,
            status=result.get("status")
        )
        
        return result
    
    async def cancel_orders(
        self,
        product_ids: list[int],
        digests: list[str],
        subaccount_name: str = "default"
    ) -> Dict[str, Any]:
        """کنسل کردن سفارشات"""
        
        cancel_request, signature = self.signer.sign_cancel_orders(
            product_ids=product_ids,
            digests=digests,
            subaccount_name=subaccount_name
        )
        
        payload = {
            "cancel_orders": cancel_request,
            "signature": signature
        }
        
        return await self._request(
            "POST",
            f"{self.rest_url}/execute",
            json=payload
        )
    
    async def cancel_all_orders(
        self,
        product_id: int,
        subaccount_name: str = "default"
    ) -> Dict[str, Any]:
        """کنسل همه سفارشات یک محصول"""
        sender = self.signer.get_subaccount_hex(subaccount_name)
        
        payload = {
            "cancel_product_orders": {
                "sender": sender,
                "productIds": [product_id]
            }
        }
        
        # Note: این هم نیاز به امضا دارد
        return await self._request(
            "POST",
            f"{self.rest_url}/execute",
            json=payload
        )
    
    async def withdraw(
        self,
        product_id: int,
        amount: int,
        subaccount_name: str = "default"
    ) -> Dict[str, Any]:
        """برداشت"""
        withdraw_request, signature = self.signer.sign_withdraw(
            product_id=product_id,
            amount=amount,
            subaccount_name=subaccount_name
        )
        
        payload = {
            "withdraw_collateral": withdraw_request,
            "signature": signature
        }
        
        return await self._request(
            "POST",
            f"{self.rest_url}/execute",
            json=payload
        )
    
    # === Queries ===
    
    async def get_subaccount_info(
        self,
        subaccount_name: str = "default"
    ) -> Dict[str, Any]:
        """دریافت اطلاعات ساب‌اکانت"""
        sender = self.signer.get_subaccount_hex(subaccount_name)
        
        return await self._request(
            "GET",
            f"{self.rest_url}/query",
            params={"type": "subaccount_info", "subaccount": sender}
        )
    
    async def get_open_orders(
        self,
        product_id: int,
        subaccount_name: str = "default"
    ) -> Dict[str, Any]:
        """دریافت سفارشات باز"""
        sender = self.signer.get_subaccount_hex(subaccount_name)
        
        return await self._request(
            "GET",
            f"{self.rest_url}/query",
            params={
                "type": "subaccount_orders",
                "product_id": product_id,
                "sender": sender
            }
        )
    
    async def get_market_liquidity(
        self,
        product_id: int,
        depth: int = 10
    ) -> Dict[str, Any]:
        """دریافت عمق بازار"""
        return await self._request(
            "GET",
            f"{self.rest_url}/query",
            params={
                "type": "market_liquidity",
                "product_id": product_id,
                "depth": depth
            }
        )
    
    async def get_fee_rates(
        self,
        subaccount_name: str = "default"
    ) -> Dict[str, Any]:
        """دریافت نرخ کارمزد"""
        sender = self.signer.get_subaccount_hex(subaccount_name)
        
        return await self._request(
            "GET",
            f"{self.rest_url}/query",
            params={"type": "fee_rates", "sender": sender}
        )