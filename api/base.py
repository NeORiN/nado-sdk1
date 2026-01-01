"""
📁 api/base.py
کلاس پایه برای API Clients
"""

import aiohttp
import asyncio
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
import structlog

from config.settings import get_settings


class BaseAPIClient(ABC):
    """کلاس پایه برای کلاینت‌های API"""
    
    def __init__(self):
        self.settings = get_settings()
        self.session: Optional[aiohttp.ClientSession] = None
        self.logger = structlog.get_logger(self.__class__.__name__)
        self._is_connected = False
    
    async def _ensure_session(self):
        """اطمینان از وجود Session"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=30)
            self.session = aiohttp.ClientSession(
                timeout=timeout,
                headers={"Accept-Encoding": "gzip, deflate, br"}
            )
    
    async def _request(
        self,
        method: str,
        url: str,
        **kwargs
    ) -> Dict[str, Any]:
        """ارسال درخواست HTTP با retry"""
        await self._ensure_session()
        
        max_retries = 3
        last_error = None
        
        for attempt in range(max_retries):
            try:
                async with self.session.request(method, url, **kwargs) as resp:
                    if resp.status == 429:  # Rate limited
                        wait_time = int(resp.headers.get("Retry-After", 5))
                        self.logger.warning(
                            "Rate limited, waiting",
                            wait_time=wait_time,
                            attempt=attempt
                        )
                        await asyncio.sleep(wait_time)
                        continue
                    
                    resp.raise_for_status()
                    return await resp.json()
                    
            except aiohttp.ClientError as e:
                last_error = e
                self.logger.warning(
                    "Request failed, retrying",
                    error=str(e),
                    attempt=attempt
                )
                await asyncio.sleep(2 ** attempt)
        
        raise last_error
    
    async def close(self):
        """بستن اتصال"""
        if self.session and not self.session.closed:
            await self.session.close()
        self._is_connected = False
    
    @property
    def is_connected(self) -> bool:
        return self._is_connected
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()