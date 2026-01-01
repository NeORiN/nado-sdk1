"""
📁 utils/signing.py
امضای EIP-712 برای نادو
"""

import time
from typing import Tuple, Dict, Any, Optional
from eth_account import Account
from eth_account.messages import encode_typed_data
from eth_account.signers.local import LocalAccount
import structlog

from config.settings import get_settings
from config.constants import X18, OrderType


class NadoSigner:
    """کلاس امضای درخواست‌های نادو با EIP-712"""
    
    # EIP-712 Domain
    DOMAIN_NAME = "Nado"
    DOMAIN_VERSION = "1"
    
    # Type definitions for EIP-712
    EIP712_TYPES = {
        "EIP712Domain": [
            {"name": "name", "type": "string"},
            {"name": "version", "type": "string"},
            {"name": "chainId", "type": "uint256"},
            {"name": "verifyingContract", "type": "address"}
        ],
        "Order": [
            {"name": "sender", "type": "bytes32"},
            {"name": "priceX18", "type": "int128"},
            {"name": "amount", "type": "int128"},
            {"name": "expiration", "type": "uint64"},
            {"name": "nonce", "type": "uint64"}
        ],
        "Cancellation": [
            {"name": "sender", "type": "bytes32"},
            {"name": "productIds", "type": "uint32[]"},
            {"name": "digests", "type": "bytes32[]"},
            {"name": "nonce", "type": "uint64"}
        ],
        "WithdrawCollateral": [
            {"name": "sender", "type": "bytes32"},
            {"name": "productId", "type": "uint32"},
            {"name": "amount", "type": "uint128"},
            {"name": "nonce", "type": "uint64"}
        ],
        "StreamAuthentication": [
            {"name": "sender", "type": "bytes32"},
            {"name": "expiration", "type": "uint64"}
        ],
        "LinkSigner": [
            {"name": "sender", "type": "bytes32"},
            {"name": "signer", "type": "bytes32"},
            {"name": "nonce", "type": "uint64"}
        ]
    }
    
    def __init__(self, private_key: str):
        """
        Args:
            private_key: کلید خصوصی (با یا بدون 0x)
        """
        self.settings = get_settings()
        self.logger = structlog.get_logger("NadoSigner")
        
        # Normalize private key
        if not private_key.startswith("0x"):
            private_key = f"0x{private_key}"
        
        self.account: LocalAccount = Account.from_key(private_key)
        self.address = self.account.address
        
        self.logger.info("Signer initialized", address=self.address)
    
    @property
    def chain_id(self) -> int:
        """Chain ID بر اساس environment"""
        if self.settings.env == "production":
            return 42161  # Arbitrum One
        return 421614  # Arbitrum Sepolia (Testnet)
    
    @property
    def verifying_contract(self) -> str:
        """آدرس قرارداد برای verification"""
        # این باید از داکیومنت نادو گرفته شود
        if self.settings.env == "production":
            return "0x..."  # Mainnet contract
        return "0x..."  # Testnet contract
    
    def get_subaccount_bytes32(self, subaccount_name: str = "default") -> bytes:
        """
        ساخت subaccount به صورت bytes32
        Format: address (20 bytes) + subaccount_name (12 bytes)
        """
        # Address without 0x
        address_bytes = bytes.fromhex(self.address[2:])
        
        # Subaccount name padded to 12 bytes
        name_bytes = subaccount_name.encode('utf-8')
        if len(name_bytes) > 12:
            name_bytes = name_bytes[:12]
        name_bytes = name_bytes.ljust(12, b'\x00')
        
        return address_bytes + name_bytes
    
    def get_subaccount_hex(self, subaccount_name: str = "default") -> str:
        """subaccount به صورت hex string"""
        return "0x" + self.get_subaccount_bytes32(subaccount_name).hex()
    
    def _get_domain(self) -> Dict[str, Any]:
        """ساخت EIP-712 domain"""
        return {
            "name": self.DOMAIN_NAME,
            "version": self.DOMAIN_VERSION,
            "chainId": self.chain_id,
            "verifyingContract": self.verifying_contract
        }
    
    def _build_typed_data(
        self,
        primary_type: str,
        message: Dict[str, Any]
    ) -> Dict[str, Any]:
        """ساخت typed data برای امضا"""
        return {
            "types": self.EIP712_TYPES,
            "primaryType": primary_type,
            "domain": self._get_domain(),
            "message": message
        }
    
    def _sign_typed_data(self, typed_data: Dict[str, Any]) -> str:
        """امضای typed data و برگرداندن signature"""
        signed = self.account.sign_typed_data(
            typed_data["domain"],
            typed_data["types"],
            typed_data["message"]
        )
        return signed.signature.hex()
    
    def generate_nonce(self) -> int:
        """تولید nonce یکتا"""
        # Nonce = timestamp_ms << 20 + random
        import random
        timestamp_ms = int(time.time() * 1000)
        random_part = random.randint(0, (1 << 20) - 1)
        return (timestamp_ms << 20) | random_part
    
    def generate_expiration(self, seconds: int = 3600) -> int:
        """تولید expiration timestamp"""
        return int(time.time()) + seconds
    
    # ═══════════════════════════════════════════════════════════════
    # Order Signing
    # ═══════════════════════════════════════════════════════════════
    
    def sign_order(
        self,
        product_id: int,
        price_x18: int,
        amount: int,  # Positive for buy, negative for sell
        expiration: Optional[int] = None,
        nonce: Optional[int] = None,
        subaccount_name: str = "default"
    ) -> Tuple[Dict[str, Any], str]:
        """
        امضای سفارش
        
        Returns:
            Tuple[order_dict, signature]
        """
        if expiration is None:
            expiration = self.generate_expiration()
        if nonce is None:
            nonce = self.generate_nonce()
        
        sender = self.get_subaccount_bytes32(subaccount_name)
        
        message = {
            "sender": sender,
            "priceX18": price_x18,
            "amount": amount,
            "expiration": expiration,
            "nonce": nonce
        }
        
        typed_data = self._build_typed_data("Order", message)
        signature = self._sign_typed_data(typed_data)
        
        # Return order in API format
        order = {
            "sender": "0x" + sender.hex(),
            "priceX18": str(price_x18),
            "amount": str(amount),
            "expiration": expiration,
            "nonce": nonce
        }
        
        return order, f"0x{signature}"
    
    def build_order_appendix(
        self,
        order_type: OrderType = OrderType.DEFAULT,
        reduce_only: bool = False,
        time_in_force: Optional[int] = None,
        trigger_price: Optional[int] = None,
        is_market: bool = False
    ) -> str:
        """
        ساخت Appendix سفارش
        
        Appendix Structure (variable length):
        - Byte 0: Flags
          - Bit 0: reduce_only
          - Bit 1: is_market
          - Bit 2-3: order_type (0=default, 1=IOC, 2=FOK, 3=PostOnly)
        - Bytes 1-4: time_in_force (optional)
        - Bytes 5-12: trigger_price (optional)
        """
        flags = 0
        
        if reduce_only:
            flags |= 0x01
        if is_market:
            flags |= 0x02
        
        # Order type in bits 2-3
        flags |= (order_type.value & 0x03) << 2
        
        appendix_bytes = bytes([flags])
        
        # Add time_in_force if specified
        if time_in_force is not None:
            appendix_bytes += time_in_force.to_bytes(4, 'big')
        
        # Add trigger_price if specified
        if trigger_price is not None:
            appendix_bytes += trigger_price.to_bytes(8, 'big')
        
        return "0x" + appendix_bytes.hex()
    
    # ═══════════════════════════════════════════════════════════════
    # Cancellation Signing
    # ═══════════════════════════════════════════════════════════════
    
    def sign_cancel_orders(
        self,
        product_ids: list[int],
        digests: list[str],
        nonce: Optional[int] = None,
        subaccount_name: str = "default"
    ) -> Tuple[Dict[str, Any], str]:
        """
        امضای کنسل سفارشات
        """
        if nonce is None:
            nonce = self.generate_nonce()
        
        sender = self.get_subaccount_bytes32(subaccount_name)
        
        # Convert digests to bytes32
        digest_bytes = [bytes.fromhex(d[2:] if d.startswith("0x") else d) for d in digests]
        
        message = {
            "sender": sender,
            "productIds": product_ids,
            "digests": digest_bytes,
            "nonce": nonce
        }
        
        typed_data = self._build_typed_data("Cancellation", message)
        signature = self._sign_typed_data(typed_data)
        
        cancel_request = {
            "sender": "0x" + sender.hex(),
            "productIds": product_ids,
            "digests": digests,
            "nonce": nonce
        }
        
        return cancel_request, f"0x{signature}"
    
    # ═══════════════════════════════════════════════════════════════
    # Withdraw Signing
    # ═══════════════════════════════════════════════════════════════
    
    def sign_withdraw(
        self,
        product_id: int,
        amount: int,
        nonce: Optional[int] = None,
        subaccount_name: str = "default"
    ) -> Tuple[Dict[str, Any], str]:
        """
        امضای برداشت
        """
        if nonce is None:
            nonce = self.generate_nonce()
        
        sender = self.get_subaccount_bytes32(subaccount_name)
        
        message = {
            "sender": sender,
            "productId": product_id,
            "amount": amount,
            "nonce": nonce
        }
        
        typed_data = self._build_typed_data("WithdrawCollateral", message)
        signature = self._sign_typed_data(typed_data)
        
        withdraw_request = {
            "sender": "0x" + sender.hex(),
            "productId": product_id,
            "amount": str(amount),
            "nonce": nonce
        }
        
        return withdraw_request, f"0x{signature}"
    
    # ═══════════════════════════════════════════════════════════════
    # Stream Authentication
    # ═══════════════════════════════════════════════════════════════
    
    def sign_stream_auth(
        self,
        expiration_ms: Optional[int] = None,
        subaccount_name: str = "default"
    ) -> Tuple[Dict[str, str], str]:
        """
        امضای احراز هویت برای Subscription WebSocket
        
        Returns:
            Tuple[tx_dict, signature]
        """
        if expiration_ms is None:
            # 60 seconds from now
            expiration_ms = int((time.time() + 60) * 1000)
        
        sender = self.get_subaccount_bytes32(subaccount_name)
        
        message = {
            "sender": sender,
            "expiration": expiration_ms
        }
        
        typed_data = self._build_typed_data("StreamAuthentication", message)
        signature = self._sign_typed_data(typed_data)
        
        tx = {
            "sender": "0x" + sender.hex(),
            "expiration": str(expiration_ms)
        }
        
        return tx, f"0x{signature}"
    
    # ═══════════════════════════════════════════════════════════════
    # Link Signer
    # ═══════════════════════════════════════════════════════════════
    
    def sign_link_signer(
        self,
        signer_address: str,
        signer_subaccount: str = "default",
        nonce: Optional[int] = None,
        subaccount_name: str = "default"
    ) -> Tuple[Dict[str, Any], str]:
        """
        امضای لینک کردن signer جدید
        """
        if nonce is None:
            nonce = self.generate_nonce()
        
        sender = self.get_subaccount_bytes32(subaccount_name)
        
        # Build signer bytes32
        signer_addr_bytes = bytes.fromhex(signer_address[2:] if signer_address.startswith("0x") else signer_address)
        signer_name_bytes = signer_subaccount.encode('utf-8')[:12].ljust(12, b'\x00')
        signer_bytes = signer_addr_bytes + signer_name_bytes
        
        message = {
            "sender": sender,
            "signer": signer_bytes,
            "nonce": nonce
        }
        
        typed_data = self._build_typed_data("LinkSigner", message)
        signature = self._sign_typed_data(typed_data)
        
        link_request = {
            "sender": "0x" + sender.hex(),
            "signer": "0x" + signer_bytes.hex(),
            "nonce": nonce
        }
        
        return link_request, f"0x{signature}"
    
    # ═══════════════════════════════════════════════════════════════
    # Utilities
    # ═══════════════════════════════════════════════════════════════
    
    def get_order_digest(
        self,
        order: Dict[str, Any],
        product_id: int
    ) -> str:
        """
        محاسبه digest یک سفارش
        این digest برای کنسل کردن سفارش لازم است
        """
        from eth_abi import encode
        from eth_utils import keccak
        
        # Encode order data
        encoded = encode(
            ['bytes32', 'int128', 'int128', 'uint64', 'uint64', 'uint32'],
            [
                bytes.fromhex(order['sender'][2:]),
                int(order['priceX18']),
                int(order['amount']),
                order['expiration'],
                order['nonce'],
                product_id
            ]
        )
        
        return "0x" + keccak(encoded).hex()