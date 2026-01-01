"""
📁 api/subscription.py
Subscription API Client (داده‌های Real-time)
"""

import asyncio
import json
import websockets
from typing import Optional, Callable, Dict, Any, List
from datetime import datetime, timedelta
import structlog

from config.settings import get_settings
from utils.signing import NadoSigner


class SubscriptionClient:
    """کلاینت Subscription API نادو"""
    
    def __init__(self, signer: NadoSigner):
        self.signer = signer
        self.settings = get_settings()
        self.logger = structlog.get_logger("SubscriptionClient")
        
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self._is_connected = False
        self._is_authenticated = False
        self._message_handlers: Dict[str, List[Callable]] = {}
        self._reconnect_attempts = 0
        self._max_reconnect_attempts = 5
        
        # Data storage
        self.funding_rates: Dict[int, float] = {}
        self.positions: Dict[int, dict] = {}
        self.order_book: Dict[int, dict] = {}
    
    @property
    def ws_url(self) -> str:
        return self.settings.nado.subscription_ws
    
    async def connect(self):
        """اتصال به WebSocket"""
        try:
            self.ws = await websockets.connect(
                self.ws_url,
                extra_headers={
                    "Sec-WebSocket-Extensions": "permessage-deflate"
                },
                ping_interval=30,
                ping_timeout=10
            )
            self._is_connected = True
            self._reconnect_attempts = 0
            
            self.logger.info("Connected to Nado Subscriptions")
            
            # Start message handler
            asyncio.create_task(self._message_loop())
            
        except Exception as e:
            self.logger.error("Connection failed", error=str(e))
            raise
    
    async def authenticate(self):
        """احراز هویت"""
        if not self._is_connected:
            raise RuntimeError("Not connected")
        
        expiration = int((datetime.now() + timedelta(seconds=60)).timestamp() * 1000)
        tx, signature = self.signer.sign_stream_auth(expiration)
        
        message = {
            "method": "authenticate",
            "id": 0,
            "tx": tx,
            "signature": signature
        }
        
        await self.ws.send(json.dumps(message))
        
        # Wait for response
        await asyncio.sleep(1)
        
        if self._is_authenticated:
            self.logger.info("Authentication successful")
        else:
            self.logger.error("Authentication failed")
            raise RuntimeError("Authentication failed")
    
    async def subscribe(self, stream_type: str, **params):
        """سابسکرایب به یک استریم"""
        message = {
            "method": "subscribe",
            "stream": {
                "type": stream_type,
                **params
            },
            "id": hash(stream_type) % 1000
        }
        
        await self.ws.send(json.dumps(message))
        self.logger.info(f"Subscribed to {stream_type}", params=params)
    
    async def subscribe_funding_rate(self, product_id: Optional[int] = None):
        """سابسکرایب به Funding Rate"""
        await self.subscribe("funding_rate", product_id=product_id)
    
    async def subscribe_position_change(self, product_id: Optional[int] = None):
        """سابسکرایب به تغییرات پوزیشن"""
        subaccount = self.signer.get_subaccount_hex()
        await self.subscribe(
            "position_change",
            subaccount=subaccount,
            product_id=product_id
        )
    
    async def subscribe_order_update(self, product_id: Optional[int] = None):
        """سابسکرایب به آپدیت سفارشات"""
        subaccount = self.signer.get_subaccount_hex()
        await self.subscribe(
            "order_update",
            subaccount=subaccount,
            product_id=product_id
        )
    
    async def subscribe_liquidation(self, product_id: Optional[int] = None):
        """سابسکرایب به لیکوییدیشن‌ها"""
        await self.subscribe("liquidation", product_id=product_id)
    
    async def subscribe_book_depth(self, product_id: int):
        """سابسکرایب به عمق اوردربوک"""
        await self.subscribe("book_depth", product_id=product_id)
    
    async def subscribe_trade(self, product_id: int):
        """سابسکرایب به معاملات"""
        await self.subscribe("trade", product_id=product_id)
    
    def on(self, event_type: str, handler: Callable):
        """ثبت handler برای یک نوع event"""
        if event_type not in self._message_handlers:
            self._message_handlers[event_type] = []
        self._message_handlers[event_type].append(handler)
    
    async def _message_loop(self):
        """لوپ دریافت پیام‌ها"""
        try:
            async for message in self.ws:
                await self._handle_message(message)
        except websockets.ConnectionClosed:
            self._is_connected = False
            await self._reconnect()
    
    async def _handle_message(self, raw_message: str):
        """پردازش پیام"""
        try:
            data = json.loads(raw_message)
            
            # Auth response
            if data.get("id") == 0 and "result" in data:
                self._is_authenticated = True
                return
            
            msg_type = data.get("type")
            
            # Update internal storage
            if msg_type == "funding_rate":
                product_id = data.get("product_id")
                rate = float(data.get("funding_rate_x18", 0)) / 1e18
                self.funding_rates[product_id] = rate
            
            elif msg_type == "position_change":
                product_id = data.get("product_id")
                self.positions[product_id] = data
            
            elif msg_type == "book_depth":
                product_id = data.get("product_id")
                self.order_book[product_id] = data
            
            # Call handlers
            handlers = self._message_handlers.get(msg_type, [])
            for handler in handlers:
                try:
                    if asyncio.iscoroutinefunction(handler):
                        await handler(data)
                    else:
                        handler(data)
                except Exception as e:
                    self.logger.error(
                        "Handler error",
                        handler=handler.__name__,
                        error=str(e)
                    )
                    
        except json.JSONDecodeError as e:
            self.logger.warning("Invalid JSON message", error=str(e))
    
    async def _reconnect(self):
        """تلاش مجدد اتصال"""
        if self._reconnect_attempts >= self._max_reconnect_attempts:
            self.logger.error("Max reconnect attempts reached")
            return
        
        self._reconnect_attempts += 1
        wait_time = 2 ** self._reconnect_attempts
        
        self.logger.info(
            "Reconnecting",
            attempt=self._reconnect_attempts,
            wait_time=wait_time
        )
        
        await asyncio.sleep(wait_time)
        await self.connect()
        
        if self._is_connected:
            await self.authenticate()
    
    async def close(self):
        """بستن اتصال"""
        if self.ws:
            await self.ws.close()
        self._is_connected = False
    
    @property
    def is_connected(self) -> bool:
        return self._is_connected
    
    @property
    def is_authenticated(self) -> bool:
        return self._is_authenticated