import aiohttp
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Optional
import logging

logger = logging.getLogger("bot_logger")


class PriceOracle:
    """Price oracle for fetching crypto token prices with caching."""

    COINGECKO_API = "https://api.coingecko.com/api/v3/simple/price"
    CACHE_TTL_SECONDS = 60  # 1 minute cache

    # CoinGecko IDs for tokens
    TOKEN_IDS = {
        "STRK": "starknet",
        "ETH": "ethereum",
        "WBTC": "wrapped-bitcoin",
    }

    def __init__(self):
        self.price_cache: Dict[str, Dict] = {}
        self.last_update: Dict[str, datetime] = {}

    async def get_token_price_usd(self, token: str) -> Optional[float]:
        """
        Get current USD price for a token.

        Args:
            token: Token symbol (STRK, ETH, WBTC)

        Returns:
            Price in USD or None if error
        """
        if not self._is_cache_valid(token):
            await self._fetch_prices()

        return self.price_cache.get(token, {}).get("usd")

    async def convert_usd_to_token(
        self, usd_amount: float, token: str
    ) -> Optional[float]:
        """
        Convert USD amount to token amount.

        Args:
            usd_amount: Amount in USD
            token: Token symbol (STRK, ETH, WBTC)

        Returns:
            Amount in token units or None if error
        """
        price = await self.get_token_price_usd(token)
        if price is None or price == 0:
            logger.error(f"Unable to get price for {token}")
            return None

        token_amount = usd_amount / price
        return round(token_amount, 8)  # Round to 8 decimal places

    async def get_all_prices(self) -> Dict[str, float]:
        """
        Get all token prices.

        Returns:
            Dictionary of token: price_usd
        """
        if not self._is_cache_valid("STRK"):
            await self._fetch_prices()

        return {token: data.get("usd", 0.0) for token, data in self.price_cache.items()}

    def _is_cache_valid(self, token: str) -> bool:
        """Check if cache is still valid for a token."""
        if token not in self.last_update:
            return False

        time_since_update = datetime.now() - self.last_update[token]
        return time_since_update < timedelta(seconds=self.CACHE_TTL_SECONDS)

    async def _fetch_prices(self):
        """Fetch prices from CoinGecko API."""
        try:
            ids = ",".join(self.TOKEN_IDS.values())
            params = {
                "ids": ids,
                "vs_currencies": "usd",
            }

            async with aiohttp.ClientSession() as session:
                async with session.get(
                    self.COINGECKO_API,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        now = datetime.now()

                        # Update cache for each token
                        for token_symbol, coingecko_id in self.TOKEN_IDS.items():
                            if coingecko_id in data:
                                self.price_cache[token_symbol] = data[coingecko_id]
                                self.last_update[token_symbol] = now

                        logger.debug(f"Updated price cache: {self.price_cache}")
                    else:
                        logger.error(f"Failed to fetch prices: HTTP {response.status}")

        except asyncio.TimeoutError:
            logger.error("Timeout fetching prices from CoinGecko")
        except Exception as e:
            logger.error(f"Error fetching prices: {e}", exc_info=True)

    def format_token_amount(self, amount: float, token: str) -> str:
        """
        Format token amount for display.

        Args:
            amount: Token amount
            token: Token symbol

        Returns:
            Formatted string
        """
        if token == "WBTC":
            return f"{amount:.6f} {token}"
        elif token == "ETH":
            return f"{amount:.4f} {token}"
        else:  # STRK
            return f"{amount:.2f} {token}"
