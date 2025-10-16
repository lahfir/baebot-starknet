import os
from redis import asyncio as aioredis
import pickle
from dataclasses import dataclass
from typing import List, Any
import logging
import time

# Setup logging
logger = logging.getLogger(__name__)


@dataclass
class PendingMessage:
    message_id: int
    chat_id: int
    user_id: int
    text: str
    initial_analysis: Any  # SpamAnalysis type
    timestamp: float


class MessageQueue:
    def __init__(self):
        redis_url = os.getenv("REDISCLOUD_URL", os.getenv("REDIS_URL"))
        if not redis_url:
            redis_host = os.getenv("REDIS_HOST", "localhost")
            redis_port = os.getenv("REDIS_PORT", 6379)
            redis_url = f"redis://{redis_host}:{redis_port}"
            logger.info("Using local Redis instance")
        else:
            logger.info("Using Heroku Redis instance")

        self.redis = aioredis.from_url(
            redis_url,
            encoding="utf-8",
            decode_responses=False,
            socket_timeout=1,
            socket_connect_timeout=1,
        )
        self.processing_queue = "spam_processing_queue"
        self.batch_size = 15  # Increased batch size
        self.buffer_size = 100  # Increased buffer size
        self.buffer_timeout = 2  # Reduced timeout

    async def add_message(self, pending_message: PendingMessage):
        """Buffer messages and flush in batches"""
        try:
            # Use pipeline for better performance
            async with self.redis.pipeline(transaction=False) as pipe:
                await pipe.lpush(self.processing_queue, pickle.dumps(pending_message))
                await pipe.execute()
        except Exception as e:
            logger.error(f"Error adding message to queue: {e}")

    async def get_batch(self) -> List[PendingMessage]:
        """Get batch of messages for processing with pipeline"""
        messages = []
        try:
            # Use pipeline to get multiple messages at once
            async with self.redis.pipeline(transaction=False) as pipe:
                for _ in range(self.batch_size):
                    pipe.rpop(self.processing_queue)
                results = await pipe.execute()

                messages = [pickle.loads(msg) for msg in results if msg is not None]

        except Exception as e:
            logger.error(f"Error getting batch from queue: {e}")
        return messages
