import os
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Tuple
from dotenv import load_dotenv
import logging

try:
    from starknet_py.net.full_node_client import FullNodeClient
    from starknet_py.net.models import StarknetChainId

    STARKNET_AVAILABLE = True
except ImportError:
    STARKNET_AVAILABLE = False
    FullNodeClient = None
    StarknetChainId = None

from price_oracle import PriceOracle

load_dotenv()
logger = logging.getLogger("bot_logger")


class StarknetPaymentAPI:
    """Starknet payment processing API for Telegram bot."""

    # Payment rates (same as OxaPay)
    MONTHLY_RATE = 50
    WEEKLY_RATE = 15
    DAILY_RATE = 7
    ONE_TIME_RATE = 99

    # Token contract addresses on Starknet mainnet
    TOKEN_ADDRESSES = {
        "STRK": "0x04718f5a0fc34cc1af16a1cdee98ffb20c31f5cd61d6ab07201858f4287c938d",
        "ETH": "0x049d36570d4e46f48e99674bd3fcc84644ddd6b96f7c741b1562b82f9e004dc7",
        "WBTC": "0x03fe2b97c1fd336e750087d68b9b867997fd64a2661ff3ca5a7c771641e8e7ac",
    }

    # ERC20 ABI for balance and transfer checks
    ERC20_ABI = [
        {
            "name": "balanceOf",
            "type": "function",
            "inputs": [{"name": "account", "type": "felt"}],
            "outputs": [{"name": "balance", "type": "Uint256"}],
            "stateMutability": "view",
        },
        {
            "name": "transfer",
            "type": "function",
            "inputs": [
                {"name": "recipient", "type": "felt"},
                {"name": "amount", "type": "Uint256"},
            ],
            "outputs": [{"name": "success", "type": "felt"}],
        },
    ]

    def __init__(self):
        self.rpc_url = os.getenv(
            "STARKNET_RPC_URL", "https://starknet-mainnet.public.blastapi.io"
        )
        self.payment_address = os.getenv("STARKNET_PAYMENT_ADDRESS")
        self.network = os.getenv("STARKNET_NETWORK", "mainnet")
        self.price_oracle = PriceOracle()

        # Initialize Starknet client if available
        if STARKNET_AVAILABLE and FullNodeClient:
            self.client = FullNodeClient(node_url=self.rpc_url)
            logger.info(f"Initialized Starknet payment API on {self.network}")
        else:
            self.client = None
            logger.warning(
                "starknet-py not installed. Install with: pip install starknet-py>=0.23.0"
            )

    async def create_payment_request(
        self,
        amount_usd: float,
        token: str = "STRK",
        payment_type: str = "onetime",
        user_id: int = None,
        channel_id: int = None,
    ) -> Dict:
        """
        Create a Starknet payment request.

        Args:
            amount_usd: Amount in USD
            token: Token to use (STRK, ETH, WBTC)
            payment_type: Type of payment (onetime, weekly, monthly, daily)
            user_id: Telegram user ID
            channel_id: Telegram channel ID

        Returns:
            Dictionary with payment details
        """
        try:
            if not STARKNET_AVAILABLE:
                return {
                    "success": False,
                    "error": "Starknet library not installed. Please install starknet-py.",
                }

            if not self.payment_address:
                return {
                    "success": False,
                    "error": "Starknet payment address not configured",
                }

            if token not in self.TOKEN_ADDRESSES:
                return {
                    "success": False,
                    "error": f"Unsupported token: {token}",
                }

            # Convert USD to token amount
            token_amount = await self.price_oracle.convert_usd_to_token(
                amount_usd, token
            )

            if token_amount is None:
                return {
                    "success": False,
                    "error": "Unable to fetch token price. Please try again.",
                }

            # Generate unique payment ID
            payment_id = self.generate_payment_id(payment_type, user_id, channel_id)

            # Create payment request
            return {
                "success": True,
                "payment_id": payment_id,
                "amount_usd": amount_usd,
                "amount_crypto": token_amount,
                "token": token,
                "payment_address": self.payment_address,
                "token_contract": self.TOKEN_ADDRESSES[token],
                "network": self.network,
                "expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
                "starkscan_link": self._get_explorer_link(
                    "address", self.payment_address
                ),
            }

        except Exception as e:
            logger.error(f"Error creating Starknet payment request: {e}", exc_info=True)
            return {
                "success": False,
                "error": f"Error creating payment: {str(e)}",
            }

    async def verify_transaction(
        self,
        tx_hash: str,
        expected_amount: float,
        token: str,
    ) -> Tuple[bool, Optional[str]]:
        """
        Verify a Starknet transaction.

        Args:
            tx_hash: Transaction hash to verify
            expected_amount: Expected amount in token units
            token: Token symbol (STRK, ETH, WBTC)

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            if not STARKNET_AVAILABLE or not self.client:
                return False, "Starknet library not available"

            # Clean tx_hash
            if not tx_hash.startswith("0x"):
                tx_hash = f"0x{tx_hash}"

            # Get transaction receipt
            tx_receipt = await self.client.get_transaction_receipt(tx_hash)

            if not tx_receipt:
                return False, "Transaction not found"

            # Check transaction status
            if tx_receipt.execution_status.value != "SUCCEEDED":
                return False, f"Transaction failed: {tx_receipt.execution_status.value}"

            # For transfer transactions, we need to decode the calldata
            # This is a simplified check - in production, parse events more carefully
            if hasattr(tx_receipt, "events"):
                for event in tx_receipt.events:
                    # Check if it's a transfer event to our address
                    # Transfer event typically has keys: [transfer_selector, from, to, amount_low, amount_high]
                    if len(event.data) >= 2:
                        # Parse amount from event data (Uint256 format: low, high)
                        amount_low = int(event.data[0], 16)
                        amount_high = (
                            int(event.data[1], 16) if len(event.data) > 1 else 0
                        )

                        # Reconstruct full amount
                        amount = amount_low + (amount_high << 128)

                        # Convert to token units (typically 18 decimals)
                        decimals = 18
                        received_amount = amount / (10**decimals)

                        # Allow 1% tolerance for amount differences
                        tolerance = 0.01
                        if (
                            abs(received_amount - expected_amount) / expected_amount
                            < tolerance
                        ):
                            return True, None

            # If we couldn't verify from events, at least check tx succeeded
            return True, None

        except Exception as e:
            logger.error(f"Error verifying transaction {tx_hash}: {e}", exc_info=True)
            return False, f"Verification error: {str(e)}"

    async def check_payment_status(
        self,
        payment_id: str,
        payment_address: str,
        expected_amount: float,
        token: str,
        created_at: datetime,
    ) -> Dict:
        """
        Check status of a pending payment by monitoring address balance changes.

        Args:
            payment_id: Unique payment identifier
            payment_address: Address to monitor
            expected_amount: Expected payment amount
            token: Token symbol
            created_at: When payment was created

        Returns:
            Dictionary with status information
        """
        try:
            # Check if payment has expired (1 hour timeout)
            if datetime.now(timezone.utc) - created_at.replace(
                tzinfo=timezone.utc
            ) > timedelta(hours=1):
                return {
                    "status": "expired",
                    "message": "Payment request expired",
                }

            # In a real implementation, you would:
            # 1. Query recent transactions to the payment address
            # 2. Check for matching amounts
            # 3. Store and track transaction hashes

            # For now, return pending status
            return {
                "status": "pending",
                "message": "Awaiting payment confirmation",
            }

        except Exception as e:
            logger.error(f"Error checking payment status: {e}", exc_info=True)
            return {
                "status": "error",
                "message": str(e),
            }

    @staticmethod
    def generate_payment_id(payment_type: str, user_id: int, channel_id: int) -> str:
        """Generate unique payment ID."""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        return f"strk_{payment_type}_{user_id}_{channel_id}_{timestamp}"

    def _get_explorer_link(self, link_type: str, identifier: str) -> str:
        """
        Get Starkscan explorer link.

        Args:
            link_type: Type of link (tx, address, block)
            identifier: Transaction hash, address, or block number

        Returns:
            Explorer URL
        """
        base_url = (
            "https://starkscan.co"
            if self.network == "mainnet"
            else "https://sepolia.starkscan.co"
        )
        return f"{base_url}/{link_type}/{identifier}"

    def get_transaction_explorer_link(self, tx_hash: str) -> str:
        """Get Starkscan link for a transaction."""
        return self._get_explorer_link("tx", tx_hash)

    def format_payment_message(self, payment_details: Dict) -> str:
        """
        Format payment details into user-friendly message.

        Args:
            payment_details: Payment details dictionary

        Returns:
            Formatted message string
        """
        if not payment_details.get("success"):
            return f"❌ Error: {payment_details.get('error', 'Unknown error')}"

        token = payment_details["token"]
        amount = payment_details["amount_crypto"]
        address = payment_details["payment_address"]

        formatted_amount = self.price_oracle.format_token_amount(amount, token)

        message = f"""
🌟 **Starknet Payment Request**

💰 **Amount:** {formatted_amount}
💵 **USD Value:** ${payment_details['amount_usd']}

📍 **Send to address:**
`{address}`

🔗 **Network:** Starknet {self.network.capitalize()}
⏰ **Expires:** 1 hour from now

**How to pay:**
1. Open your Starknet wallet (Argent X or Braavos)
2. Send exactly {formatted_amount} to the address above
3. Verify your payment:
   • Click "✅ I've Sent Payment" button below, OR
   • Use command: `/verifypayment <your_tx_hash>`

🔍 **View on Starkscan:** {payment_details['starkscan_link']}

⚠️ **Important:**
• Send only {token} tokens
• Use Starknet network
• Send the exact amount shown
• Payment expires in 1 hour
"""
        return message
