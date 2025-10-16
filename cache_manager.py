import os
from redis import asyncio as aioredis
import pickle
from datetime import datetime, timedelta
import logging
from typing import Set, Optional, Any, Dict
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class BotPermissions:
    can_delete_messages: bool
    can_restrict_members: bool
    can_ban_users: bool
    is_admin: bool


@dataclass
class CacheConfig:
    admin_ids_ttl: int = 3600  # 1 hour
    bot_permissions_ttl: int = 1800  # 30 minutes
    user_permissions_ttl: int = 900  # 15 minutes


class CacheManager:
    def __init__(self):
        redis_url = os.getenv("REDISCLOUD_URL", os.getenv("REDIS_URL"))
        if not redis_url:
            redis_host = os.getenv("REDIS_HOST", "localhost")
            redis_port = os.getenv("REDIS_PORT", 6379)
            redis_url = f"redis://{redis_host}:{redis_port}"

        self.redis = aioredis.from_url(
            redis_url,
            encoding="utf-8",
            decode_responses=False,
            socket_timeout=1,
            socket_connect_timeout=1,
        )
        self.config = CacheConfig()

    async def get_admin_ids(self, chat_id: int) -> Optional[Set[int]]:
        """Get cached admin IDs for a chat"""
        try:
            key = f"admin_ids:{chat_id}"
            cached = await self.redis.get(key)
            if cached:
                return pickle.loads(cached)
            return None
        except Exception as e:
            logger.error(f"Error getting admin IDs from cache: {e}")
            return None

    async def set_admin_ids(self, chat_id: int, admin_ids: Set[int]):
        """Cache admin IDs for a chat"""
        try:
            key = f"admin_ids:{chat_id}"
            await self.redis.setex(
                key, self.config.admin_ids_ttl, pickle.dumps(admin_ids)
            )
        except Exception as e:
            logger.error(f"Error caching admin IDs: {e}")

    async def get_bot_permissions(self, chat_id: int) -> Optional[BotPermissions]:
        """Get cached bot permissions for a chat"""
        try:
            key = f"bot_perms:{chat_id}"
            cached = await self.redis.get(key)
            if cached:
                return pickle.loads(cached)
            return None
        except Exception as e:
            logger.error(f"Error getting bot permissions from cache: {e}")
            return None

    async def set_bot_permissions(self, chat_id: int, permissions: BotPermissions):
        """Cache bot permissions for a chat"""
        try:
            key = f"bot_perms:{chat_id}"
            await self.redis.setex(
                key, self.config.bot_permissions_ttl, pickle.dumps(permissions)
            )
        except Exception as e:
            logger.error(f"Error caching bot permissions: {e}")

    async def invalidate_chat_cache(self, chat_id: int):
        """Invalidate all cache entries for a chat"""
        try:
            keys = [
                f"admin_ids:{chat_id}",
                f"bot_perms:{chat_id}",
            ]
            await self.redis.delete(*keys)
        except Exception as e:
            logger.error(f"Error invalidating chat cache: {e}")
