import logging
import os
from logtail import LogtailHandler
import colorlog
from logging import getLogger, Formatter
import time
import aiofiles
import aiohttp
from datetime import datetime, timedelta, timezone
from telethon import Button, TelegramClient, events
from telethon.tl.functions.channels import GetParticipantsRequest, EditBannedRequest
from telethon.tl.types import (
    ChannelParticipantAdmin,
    ChannelParticipantCreator,
    MessageActionChatAddUser,
    MessageActionChatDeleteUser,
    ChannelParticipantsAdmins,
    MessageFwdHeader,
    PeerChannel,
    PeerUser,
    InputMediaPhoto,
    InputMediaDocument,
    PeerChat,
    MessageMediaPhoto,
    MessageMediaDocument,
    InputPeerChat,
    ChannelParticipantsRecent,
    InputPeerUser,
    InputPeerChannel,
    ChatBannedRights,
)
from telethon.errors.rpcerrorlist import (
    ChatAdminRequiredError,
    FloodWaitError,
    ForbiddenError,
    UserKickedError,
    UserNotParticipantError,
    RpcCallFailError,
    RpcMcgetFailError,
    AuthKeyUnregisteredError,
    MessageNotModifiedError,
    MessageIdInvalidError,
    MessageAuthorRequiredError,
    ChannelPrivateError,
    UserIsBlockedError,
    UserRestrictedError,
)
import pymongo
from dotenv import load_dotenv
from enum import Enum
import asyncio
from dateutil.parser import parse
from oxapay import OxaPayAPI
from starknet_payment import StarknetPaymentAPI
from firebase_utils import delete_from_firebase, upload_to_firebase
from telethon.extensions import markdown
from telethon import types
import validators
from openai import OpenAI
from openai import OpenAIError
import re
from bson import ObjectId
import json
from pydantic import BaseModel
from typing import List, Optional
from spam_filter import SpamFilter, SpamAnalysis
from cache_manager import CacheManager, BotPermissions

load_dotenv()


class CustomMarkdown:
    @staticmethod
    def parse(text):
        text, entities = markdown.parse(text)
        for i, e in enumerate(entities):
            if isinstance(e, types.MessageEntityTextUrl):
                if e.url == "spoiler":
                    entities[i] = types.MessageEntitySpoiler(e.offset, e.length)
                elif e.url.startswith("emoji/"):
                    entities[i] = types.MessageEntityCustomEmoji(
                        e.offset, e.length, int(e.url.split("/")[1])
                    )
            elif isinstance(e, types.MessageEntityBold):
                entities[i] = types.MessageEntityBold(e.offset, e.length)
        return text, entities

    @staticmethod
    def unparse(text, entities):
        for i, e in enumerate(entities or []):
            if isinstance(e, types.MessageEntityCustomEmoji):
                entities[i] = types.MessageEntityTextUrl(
                    e.offset, e.length, f"emoji/{e.document_id}"
                )
            elif isinstance(e, types.MessageEntitySpoiler):
                entities[i] = types.MessageEntityTextUrl(e.offset, e.length, "spoiler")
            elif isinstance(e, types.MessageEntityBold):
                # Keep bold entities as they are
                pass
        return markdown.unparse(text, entities)


def setup_logger():
    logger = getLogger("bot_logger")
    log_level = os.environ.get("LOG_LEVEL", "DEBUG")
    logger.setLevel(getattr(logging, log_level))

    # Logtail handler (without colors)
    logtail_token = os.environ.get("LOGTAIL_TOKEN")
    if logtail_token:
        logtail_handler = LogtailHandler(source_token=logtail_token)
        logtail_formatter = Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        logtail_handler.setFormatter(logtail_formatter)
        logger.addHandler(logtail_handler)
    else:
        print("LOGTAIL_TOKEN not found. Logtail logging is disabled.")

    # Console handler (with colors)
    console_handler = colorlog.StreamHandler()
    console_formatter = colorlog.ColoredFormatter(
        "%(log_color)s%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        log_colors={
            "DEBUG": "cyan",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "red,bg_white",
        },
    )
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)

    return logger


logger = setup_logger()

# Define custom log levels with colors
logging.addLevelName(logging.INFO + 1, "PAYMENT")
logging.addLevelName(logging.INFO + 2, "CHANNEL")
logging.addLevelName(logging.INFO + 3, "USER")
logging.addLevelName(logging.INFO + 4, "COMMAND")

# Set log levels for other libraries
logging.getLogger("asyncio").setLevel(logging.WARNING)
logging.getLogger("telethon").setLevel(logging.WARNING)
logging.getLogger("pymongo").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)


# Custom logging functions
def log_payment(message):
    logger.log(logging.INFO + 1, f"\033[95m{message}\033[0m")  # Light Magenta


def log_channel(message):
    logger.log(logging.INFO + 2, f"\033[94m{message}\033[0m")  # Light Blue


def log_user(message):
    logger.log(logging.INFO + 3, f"\033[96m{message}\033[0m")  # Light Cyan


def log_command(message):
    logger.log(logging.INFO + 4, f"\033[92m{message}\033[0m")  # Light Green


class State(Enum):
    IDLE = "IDLE"
    AWAITING_SEARCH_PHRASE = "AWAITING_SEARCH_PHRASE"
    # AWAITING_EMAIL = "AWAITING_EMAIL"
    AWAITING_CUSTOM_PING = "AWAITING_CUSTOM_PING"
    AWAITING_CUSTOM_MESSAGE = "AWAITING_CUSTOM_MESSAGE"
    AWAITING_AD_LABEL = "AWAITING_AD_LABEL"
    AWAITING_AD_URL = "AWAITING_AD_URL"
    AWAITING_GLOBAL_MESSAGE = "AWAITING_GLOBAL_MESSAGE"
    AWAITING_SCHEDULER_INPUT = "AWAITING_SCHEDULER_INPUT"  # New state
    AWAITING_NOTIFICATION_INPUT = "AWAITING_NOTIFICATION_INPUT"  # New state
    AWAITING_STARKNET_TX_HASH = (
        "AWAITING_STARKNET_TX_HASH"  # New state for Starknet payment verification
    )


# Constants
API_ID = os.getenv("API_ID")
API_HASH = os.getenv("API_HASH")
BOT_TOKEN = os.getenv("BOT_TOKEN")
MONGO_URI = os.getenv("MONGO_URI")
PING_IMAGE_DEFAULT_URL = os.getenv("PING_IMAGE_DEFAULT_URL")
DB_NAME = "badactors"
INFO_COLLECTION_NAME = "info"
CHANNELS_COLLECTION_NAME = "channels"
REMOVED_USERS_COLLECTION_NAME = "removed_users"
PAYMENT_DETAILS_COLLECTION_NAME = "payment_details"
ENGAGED_USERS_COLLECTION_NAME = "engaged_users"
IMAGES_COLLECTION_NAME = "images"
FILTERS_COLLECTION_NAME = "filters"
AD_SPACES_COLLECTION_NAME = "ad_spaces"
AD_CLICKS_COLLECTION_NAME = "ad_clicks"
FIREBASE_BUCKET = os.getenv("FIREBASE_STORAGE_BUCKET")
TOTAL_COUNT = 20000
PHONE = os.getenv("PHONE")
CATEGORIES = ["deleted", "hidden", "scam", "fake"]
TOTAL_ITEMS_PER_PAGE = 20
HOURS_1 = 60 * 60
HOURS_2 = 2 * 60 * 60
HOURS_4 = 4 * 60 * 60
HOURS_12 = 12 * 60 * 60
HOURS_24 = 24 * 60 * 60
HOURS_36 = 36 * 60 * 60
HOURS_48 = 48 * 60 * 60
MINUTES_15 = 15 * 60
MINUTES_30 = 30 * 60
DAYS_7 = 7 * 24 * 60 * 60
DAYS_14 = 14 * 24 * 60 * 60
DAYS_30 = 30 * 24 * 60 * 60
MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
llm = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
)
SUPER_ADMIN_ID = str(os.getenv("ADMIN_ID"))

# Add new collection name at the top with other constants
GLOBAL_ADSPACES_COLLECTION_NAME = "global_adspaces"

# Add these constants at the top
DAILY_ENGAGEMENT_COLLECTION = "daily_engagement"
DAILY_RESET_INTERVAL = 24 * 60 * 60  # 24 hours in seconds

GLOBAL_MESSAGES_COLLECTION_NAME = "global_messages"


async def cancel_all_tasks():
    current_task = asyncio.current_task()
    all_tasks = [task for task in asyncio.all_tasks() if task is not current_task]

    for task in all_tasks:
        if not task.done():
            task.cancel()
            try:
                await task  # Wait for the task to be cancelled
            except asyncio.CancelledError:
                logger.debug("Task was cancelled")
            except Exception as e:
                logger.error(f"An error occurred while cancelling a task: {e}")


def ensure_timezone_aware(dt):
    """Ensure the datetime object is timezone-aware, defaulting to UTC."""
    if dt is None or (dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None):
        return dt.replace(tzinfo=timezone.utc)
    return dt


def calculate_time_difference(start_time, now_utc):
    if start_time.tzinfo is None:
        start_time = start_time.replace(tzinfo=timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    return (now_utc - start_time).total_seconds()


def calculate_next_notification_time(start_time, interval_seconds, now):
    if start_time.tzinfo is None:
        start_time = start_time.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    time_elapsed = now - start_time
    intervals_passed = time_elapsed.total_seconds() // interval_seconds

    next_notification_time = start_time + timedelta(
        seconds=(intervals_passed + 1) * interval_seconds
    )

    if time_elapsed.total_seconds() % interval_seconds == 0:
        next_notification_time = now

    return next_notification_time


class ChatGPTSpamAnalysis(BaseModel):
    is_ad: bool
    confidence: float
    reason: str
    detected_patterns: List[str]


class AdminBot:
    def __init__(
        self,
        api_id,
        api_hash,
        bot_token,
        mongo_uri,
        db_name,
        info_collection_name,
        channels_collection_name,
        removed_users_collection_name,
        payment_details_collection_name,
        engaged_users_collection_name,
        images_collection_name,
        filters_collection_name,
        ad_spaces_collection_name,
        ad_clicks_collection_name,
        global_adspaces_collection_name,
        daily_engagement_collection_name,
        global_messages_collection_name="global_messages",
    ):
        self.client = TelegramClient("bot", api_id, api_hash)
        self.mongo_client = pymongo.MongoClient(mongo_uri)
        self.db = self.mongo_client[db_name]
        self.info_collection = self.db[info_collection_name]
        self.channels_collection = self.db[channels_collection_name]
        self.removed_users_collection = self.db[removed_users_collection_name]
        self.payment_details_collection = self.db[payment_details_collection_name]
        self.engaged_users_collection = self.db[engaged_users_collection_name]
        self.images_collection = self.db[images_collection_name]
        self.filters_collection = self.db[filters_collection_name]
        self.ad_spaces_collection = self.db[ad_spaces_collection_name]
        self.ad_clicks_collection = self.db[ad_clicks_collection_name]
        self.global_adspaces_collection = self.db[global_adspaces_collection_name]
        self.daily_engagement_collection = self.db[daily_engagement_collection_name]
        self.global_messages_collection_name = global_messages_collection_name
        self.temp_data = {}
        self.states = {}
        self.admin_cache = {}
        self.last_search_message = {}
        self.matching_users = {}
        self.cache_expiry_time = 600
        self.selected_chat_id = None
        self.scheduler_initialized = False
        self.job_tasks = {}
        self.ENGAGEMENT_THRESHOLD = 500
        self.is_running = True
        self.stop_event = asyncio.Event()
        self.active_message = None
        self.ad_button_text = "Trade $BAE token on BULLX !"
        self.ad_button_url = "https://t.me/BullxBetaBot?start=access_6YZ4WO3EP49"
        self.ad_cache = {}
        self.ad_cache_expiry = 300  # 5 minutes
        self.channel_cache = {}
        self.channel_cache_expiry = 300  # 5 minutes
        self.user_info_cache = {}
        self.user_info_cache_expiry = 300  # 5 minutes
        self.chat_histories = {}
        self.bot_profile_photo = None
        self.bot_photo_cache_expiry = None
        self.BOT_PHOTO_CACHE_DURATION = 3600  # Cache for 1 hour
        self.engaged_users_collection.create_index(
            [
                ("chat_id", 1),
                ("engagement_count", -1),
            ]
        )

        # Add default spam settings
        self.default_spam_settings = {
            "enabled": False,
            "max_violations": 3,
            "action": "warn",
            "sensitivity": "high",
        }

        self.spam_filter = SpamFilter()  # Initialize spam filter
        self.max_concurrent_tasks = 10
        self.bot_user_id = int(bot_token.split(":")[0])
        self.cache_manager = CacheManager()
        self.starknet_payment = StarknetPaymentAPI()  # Initialize Starknet payment API

    async def initialize(self):
        """Initialize bot components and collections."""
        try:
            await self._init_daily_engagement()
            await self._init_collections()
            logger.info("Bot initialization completed successfully")
        except Exception as e:
            logger.error(f"Error during bot initialization: {e}")
            raise

    async def _init_daily_engagement(self):
        """Saet up daily engagement tracking collection and indexes."""
        try:
            indexes = [
                ([("chat_id", 1), ("user_id", 1)], {"unique": True}),
                ([("chat_id", 1), ("engagement_count", -1)], {}),
                ([("reset_time", 1)], {"expireAfterSeconds": DAILY_RESET_INTERVAL}),
            ]

            for fields, options in indexes:
                self.daily_engagement_collection.create_index(fields, **options)

            logger.info("Daily engagement tracker initialized")
        except Exception as e:
            logger.error(f"Error initializing daily engagement tracker: {e}")
            raise

    async def _init_collections(self):
        """Initialize MongoDB collections if they don't exist."""
        try:
            collections = [
                self.info_collection.name,
                self.channels_collection.name,
                self.removed_users_collection.name,
                self.payment_details_collection.name,
                self.engaged_users_collection.name,
                self.images_collection.name,
                self.filters_collection.name,
                self.ad_spaces_collection.name,
                self.ad_clicks_collection.name,
                self.global_adspaces_collection.name,
                self.daily_engagement_collection.name,
                self.global_messages_collection_name,
            ]

            for name in collections:
                if name not in self.db.list_collection_names():
                    self.db.create_collection(name)

            logger.debug("Collections initialized")

            self.global_messages_collection = self.db[
                self.global_messages_collection_name
            ]
            self.global_messages_collection.create_index(
                [("sent_at", pymongo.DESCENDING)]
            )
        except Exception as e:
            logger.error(f"Error initializing collections: {e}")
            raise

    async def start(self):
        try:
            await self.client.start(bot_token=BOT_TOKEN)
            self.bot_details = await self.client.get_me()
            self.bot_username = self.bot_details.username
            self.bot_user_id = self.bot_details.id

            self.client.add_event_handler(
                self.handle_start, events.NewMessage(pattern="/start")
            )
            self.client.add_event_handler(
                self.handle_command, events.NewMessage(pattern="/remove_|/search")
            )
            self.client.add_event_handler(self.handle_callback, events.CallbackQuery())
            self.client.add_event_handler(self.handle_message, events.NewMessage())
            self.client.add_event_handler(self.handle_setup, events.ChatAction())
            self.client.add_event_handler(
                self.handle_message_edited, events.MessageEdited()
            )
            self.client.add_event_handler(
                self.handle_top10, events.NewMessage(pattern="/top10")
            )
        except Exception as e:
            logger.error(f"Failed to start the bot: {e}")

    async def safe_send_message(self, user_id, message, buttons=None):
        try:
            message = await self.client.send_message(
                user_id,
                message,
                parse_mode="HTML",
                buttons=buttons,
            )
            return message
        except FloodWaitError as e:
            logger.warning(f"Rate limit exceeded. Sleeping for {e.seconds} seconds.")
            await asyncio.sleep(e.seconds)
            message = await self.client.send_message(user_id, message)
            return message
        except ValueError as e:
            logger.error(f"Invalid peer ID provided: {e}")
            return None
        except Exception as e:
            logger.error(f"Failed to send message: {e}")
            return None

    async def pin_and_mention(self, chat, message):
        try:
            # Initialize buttons list
            buttons = []

            # Add channel-specific ad button if exists
            ad_label, ad_url = await self.get_ad_details(chat.id)
            if ad_label and ad_url:
                ad_button = await self.create_ad_buttons(
                    ad_label, ad_url, chat_id=chat.id
                )
                if ad_button:
                    buttons.extend(ad_button)  # Use extend instead of append
            else:
                buttons.append([Button.url(self.ad_button_text, self.ad_button_url)])

            # Add global ad buttons - get them all at once
            global_buttons = await self.create_ad_buttons(
                None, None, is_global=True, chat_id=chat.id
            )
            if global_buttons:
                buttons.extend(global_buttons)

            if buttons:
                await self.client.edit_message(chat, message, buttons=buttons)
            await self.client.pin_message(chat, message, notify=True)

        except Exception as e:
            logger.error(f"Failed to edit/pin message: {str(e)}", exc_info=True)

    async def schedule_billing(self):
        """Scheduled task to check and send invoices for upcoming payments."""
        logger.debug("RUNNING BILLING")
        try:
            today = datetime.now(timezone.utc)
            subscriptions = self.payment_details_collection.find(
                {"next_billing_date": {"$lte": today}, "status": "active"}
            )
            for subscription in subscriptions:
                response = OxaPayAPI.create_invoice(
                    amount=subscription["amount"],
                    order_id=OxaPayAPI.generate_order_id(
                        "renew", subscription["admin_id"], subscription["channel_id"]
                    ),
                    description=f"Renewal for {subscription['payment_type']} subscription",
                )
                result = OxaPayAPI.handle_response(response)
                if result["success"]:
                    if subscription["payment_type"] == "weekly":
                        new_billing_date = today + timedelta(weeks=1)
                    elif subscription["payment_type"] == "monthly":
                        new_billing_date = today + timedelta(days=30)
                    elif subscription["payment_type"] == "daily":
                        new_billing_date = today + timedelta(days=1)

                    self.payment_details_collection.update_one(
                        {"_id": subscription["_id"]},
                        {
                            "$set": {
                                "next_billing_date": new_billing_date,
                                "status": "renewed",
                            }
                        },
                    )
                    admin_chat = await self.fetch_chat_entity(subscription["admin_id"])
                    ad_label, ad_url = await self.get_ad_details(
                        subscription["channel_id"]
                    )
                    buttons = []
                    if ad_label and ad_url:
                        buttons.extend(
                            await self.create_ad_buttons(
                                ad_label, ad_url, chat_id=subscription["channel_id"]
                            )
                        )
                    else:
                        buttons.append(
                            [Button.url(self.ad_button_text, self.ad_button_url)]
                        )
                    global_ads = await self.get_global_ad_details()
                    if global_ads:
                        for ad in global_ads:
                            buttons.extend(
                                await self.create_ad_buttons(
                                    ad[0],  # ad_label
                                    ad[1],  # ad_url
                                    is_global=True,
                                    chat_id=subscription["channel_id"],
                                )
                            )
                    message = await self.client.send_message(
                        admin_chat,
                        f"Renewal invoice sent. Please complete your payment: {result['pay_link']}. If not completed within a hour, your subscription will be cancelled\n\nReturn once blockchain confirms - Type /start to Activate BAEBOT",
                        buttons=buttons,
                    )
                    logger.debug(f"Renewal invoice sent to {admin_chat.username}")
                    await self.client.pin_message(admin_chat, message, notify=True)
                else:
                    logger.error(f"Failed to create invoice: {result}")
        except Exception as e:
            logger.error(f"Error during billing: {e}")

    async def refresh_admin_cache(self):
        """Scheduled task to refresh the admin cache."""
        try:
            now = datetime.now(timezone.utc)
            keys_to_delete = [
                key for key, value in self.admin_cache.items() if value["expiry"] < now
            ]
            for key in keys_to_delete:
                del self.admin_cache[key]
        except Exception as e:
            logger.error(f"Error refreshing admin cache: {e}")

    async def send_engagement_message(self, chat_id, current_time):
        admin_id = None
        chat_name = str(chat_id)
        try:
            channel_info = await self.get_channel_info(chat_id)
            if not channel_info:
                logger.error(f"No channel info found for chat_id {chat_id}")
                return

            last_notification_time = channel_info.get("last_notification_time")
            if last_notification_time:
                last_notification_time = ensure_timezone_aware(last_notification_time)
                current_time = ensure_timezone_aware(current_time)
                time_since_last_notification = (
                    current_time - last_notification_time
                ).total_seconds()
                if time_since_last_notification < 60:
                    logger.info(
                        f"Skipping notification for chat {chat_id} due to recent message ({time_since_last_notification:.2f} seconds ago)"
                    )
                    return

            info = (
                await self.get_user_info(channel_info["admin_id"])
                if channel_info.get("admin_id", None)
                else await self.get_user_info_by_channel_id(chat_id)
            )
            admin_id = info.get("admin_id", None) if info else None

            try:
                chat = await self.fetch_chat_entity(chat_id)
            except Exception as e:
                logger.error(f"Failed to get entity for chat_id {chat_id}: {e}")
                return

            scheduler_start_time = channel_info.get("scheduler_start_time")
            inactivity_duration = channel_info.get("inactivity_duration", HOURS_24)
            custom_message = channel_info.get("custom_ping_message", None)
            custom_image_url = channel_info.get(
                "custom_ping_image_url", PING_IMAGE_DEFAULT_URL
            )

            engaged_users_message = ""
            try:
                top_users = await self.get_daily_top_users(chat_id)
                if top_users:
                    engaged_users_message += "\n\nTop 10 engaged users:\n"
                    number_emojis = [
                        "1",
                        "2",
                        "3",
                        "4",
                        "5",
                        "6",
                        "7",
                        "8",
                        "9",
                        "10",
                    ]
                    valid_users = []

                    for user_data in top_users:
                        try:
                            user_id = user_data["user_id"]
                            user_entity = await self.fetch_chat_entity(user_id)
                            if user_entity:
                                username = user_entity.username or f"User{user_id}"
                                valid_users.append(
                                    (username, user_data["engagement_count"])
                                )
                        except Exception as e:
                            logger.error(f"Error fetching user {user_id}: {e}")
                            continue

                    for idx, (username, count) in enumerate(valid_users):
                        if idx < len(number_emojis):
                            engaged_users_message += (
                                f"{number_emojis[idx]} @{username} - {count} messages\n"
                            )

                    engaged_users_message += (
                        "\nNote: Engagement counts include messages and reactions"
                    )
            except Exception as e:
                logger.error(f"Error getting top users: {e}")

            if scheduler_start_time:
                scheduler_start_time = ensure_timezone_aware(scheduler_start_time)
                current_time = ensure_timezone_aware(current_time)

                time_until_removal = scheduler_start_time - current_time
                hours_until_removal = time_until_removal.total_seconds() / 3600

                if hours_until_removal < 0.1:
                    time_info = "Inactive user removal is imminent."
                elif hours_until_removal < 24:
                    time_info = f"[Inactive users will be removed in {hours_until_removal:.1f} hours](spoiler)"
                else:
                    days_until_removal = hours_until_removal / 24
                    time_info = f"[Inactive users will be removed in {days_until_removal:.1f} days](spoiler)"
            else:
                time_info = ""

            if custom_message:
                message_text = f"{custom_message}\n\n{engaged_users_message}" + (
                    f"\n\n{time_info}" if time_info else ""
                )
            else:
                message_text = (
                    f"Scanning inactive users - Be sure to engage and chat.\n\n{engaged_users_message}"
                    + (f"\n\n{time_info}" if time_info else "")
                )

            try:
                if custom_image_url:
                    try:
                        async with aiohttp.ClientSession() as session:
                            async with session.get(custom_image_url) as resp:
                                if resp.status == 200:
                                    file_extension = os.path.splitext(custom_image_url)[
                                        1
                                    ].lower()
                                    if file_extension in [
                                        ".jpg",
                                        ".jpeg",
                                        ".png",
                                        ".gif",
                                        ".mp4",
                                    ]:
                                        message = await self.client.send_file(
                                            chat,
                                            custom_image_url,
                                            caption=message_text,
                                            parse_mode=CustomMarkdown(),
                                            force_document=False,
                                            link_preview=False,
                                        )
                                    else:
                                        raise ValueError(
                                            f"Unsupported file type: {file_extension}"
                                        )
                                else:
                                    raise ValueError(
                                        f"Failed to fetch media: HTTP {resp.status}"
                                    )
                    except Exception as e:
                        logger.error(f"Error sending media for {chat_name}: {e}")
                        message = await self.client.send_message(
                            chat,
                            message_text,
                            parse_mode=CustomMarkdown(),
                            link_preview=False,
                        )
                else:
                    message = await self.client.send_message(
                        chat,
                        message_text,
                        parse_mode=CustomMarkdown(),
                        link_preview=False,
                    )

                try:
                    await self.pin_and_mention(chat, message)
                except ChatAdminRequiredError:
                    logger.warning(
                        f"Bot doesn't have pin message permission in {chat_name}"
                    )

                self.channels_collection.update_one(
                    {"chat_id": chat_id},
                    {"$set": {"last_notification_time": current_time}},
                )
                self.invalidate_channel_cache(chat_id)
            except ChatAdminRequiredError:
                if admin_id:
                    await self.notify_admin_of_error(
                        admin_id,
                        f"Bot lacks necessary permissions in <b>{chat_name}</b>. Please ensure the bot has admin rights.",
                    )
                logger.warning(f"Bot lacks necessary permissions in {chat_name}")
            except ForbiddenError as e:
                if admin_id:
                    await self.notify_admin_of_error(
                        admin_id,
                        f"Bot is forbidden in the channel <b>{chat_name}</b>: {e.message}",
                    )
                logger.warning(
                    f"Bot is forbidden in the channel {chat_name}: {e.message}"
                )
        except Exception as e:
            if admin_id:
                await self.notify_admin_of_error(
                    admin_id,
                    f"Error sending engagement message to <b>{chat_name}</b>: {str(e)}",
                )
            logger.error(f"Error sending engagement message to {chat_name}: {str(e)}")

    async def send_scheduler_start_message(self):
        try:
            channels = self.channels_collection.find(
                {
                    "scheduled_inactive_removal": True,
                }
            )

            for channel in channels:
                user_info = self.info_collection.find_one(
                    {"channels": channel["chat_id"], "is_active": True}
                )

                if user_info:
                    admin = await self.fetch_chat_entity(user_info.get("admin_id"))
                    if channel.get("notification_interval"):
                        await self.client.send_message(
                            admin,
                            f"Notification interval set. Next check in {(channel.get('notification_interval', 0) or 0) /3600} hours.",
                            parse_mode="html",
                        )
        except Exception as e:
            logger.error(f"Error sending scheduler start message: {e}")

    async def cleanup_old_tasks(self):
        try:
            for task in asyncio.all_tasks():
                if not task.done():
                    logger.debug(f"Cancelling old task: {task}")
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        logger.debug(f"Task {task} cancelled.")
        except Exception as e:
            logger.error(f"Error cleaning up old tasks: {e}")

    async def handle_pre_engagement_notifications(self, channels, now_utc):
        try:
            now_utc = ensure_timezone_aware(now_utc)
            for channel in channels:
                scheduler_start_time = channel.get("scheduler_start_time")
                inactivity_duration = channel.get("inactivity_duration")
                if not scheduler_start_time or not inactivity_duration:
                    continue

                scheduler_start_time = ensure_timezone_aware(scheduler_start_time)
                removal_time = scheduler_start_time + timedelta(
                    seconds=inactivity_duration
                )
                pre_engagement_time = removal_time - timedelta(minutes=10)

                last_pre_notification_time = channel.get("last_pre_notification_time")
                if last_pre_notification_time:
                    last_pre_notification_time = ensure_timezone_aware(
                        last_pre_notification_time
                    )

                if now_utc >= pre_engagement_time and (
                    not last_pre_notification_time
                    or last_pre_notification_time < pre_engagement_time
                ):
                    try:
                        chat = await self.fetch_chat_entity(channel["chat_id"])
                        if not chat:
                            logger.error(
                                f"Could not fetch chat entity for {channel['chat_id']}"
                            )
                            continue

                        minutes_to_removal = int(
                            (removal_time - now_utc).total_seconds() / 60
                        )
                        ad_label, ad_url = await self.get_ad_details(channel["chat_id"])
                        buttons = []
                        if ad_label and ad_url:
                            buttons.extend(
                                await self.create_ad_buttons(
                                    ad_label, ad_url, chat_id=channel["chat_id"]
                                )
                            )
                        else:
                            buttons.append(
                                [Button.url(self.ad_button_text, self.ad_button_url)]
                            )
                        global_ads = await self.get_global_ad_details()
                        if global_ads:
                            for ad in global_ads:
                                buttons.extend(
                                    await self.create_ad_buttons(
                                        ad[0],  # ad_label
                                        ad[1],  # ad_url
                                        is_global=True,
                                        chat_id=channel["chat_id"],
                                    )
                                )

                        message = await self.client.send_message(
                            chat,
                            f"This is your final chance to engage - [{minutes_to_removal}](spoiler) minute warning!",
                            parse_mode=CustomMarkdown(),
                            buttons=buttons,
                        )
                        await self.client.pin_message(chat, message, notify=True)

                        self.channels_collection.update_one(
                            {"_id": channel["_id"]},
                            {"$set": {"last_pre_notification_time": now_utc}},
                        )
                        self.invalidate_channel_cache(channel["chat_id"])
                        logger.info(
                            f"Sent pre-engagement notification for channel {channel['chat_id']} at {now_utc}"
                        )
                    except Exception as e:
                        logger.error(
                            f"Failed to send pre-engagement message to chat {channel['chat_id']}: {e}"
                        )

        except Exception as e:
            logger.error(f"Error handling pre-engagement notifications: {e}")

    async def handle_notifications(self, channels, now_utc):
        try:
            for channel in channels:
                start_time = channel.get("notification_start_time")
                if start_time:
                    interval_seconds = channel["notification_interval"]
                    start_time = ensure_timezone_aware(start_time)
                    now_utc = ensure_timezone_aware(now_utc)

                    if now_utc >= start_time:
                        await self.send_engagement_message(
                            channel["chat_id"],
                            now_utc,
                        )
                        next_start_time = start_time + timedelta(
                            seconds=interval_seconds
                        )
                        self.channels_collection.update_one(
                            {"_id": channel["_id"]},
                            {"$set": {"notification_start_time": next_start_time}},
                        )
                        self.invalidate_channel_cache(channel["chat_id"])
                    else:
                        pass
        except Exception as e:
            logger.error(f"Error handling notifications: {e}")

    async def notify_admin_of_error(self, admin_id, error_message):
        try:
            if admin_id is not None:
                await self.safe_send_message(
                    admin_id,
                    f"⚠️ <b>Error Notification</b> ⚠️\n\n{error_message}",
                )
            else:
                logger.error(f"Unable to notify admin: {error_message}")
        except Exception as e:
            logger.error(f"Failed to notify admin of error: {e}")

    async def get_user_info_by_channel_id(self, chat_id):
        try:
            info = self.info_collection.find_one({"channels": {"$in": [chat_id]}})
            return info
        except Exception as e:
            logger.error(f"Error getting user info for channel {chat_id}: {e}")
            return None

    async def handle_inactive_removal(self, channels, now_utc):
        try:
            for channel in channels:
                try:
                    if not channel.get("chat_id"):
                        logger.error(f"Invalid channel data: {channel}")
                        continue

                    try:
                        chat = await self.fetch_chat_entity(channel["chat_id"])
                        if not chat:
                            logger.error(
                                f"Could not fetch chat for ID {channel['chat_id']}"
                            )
                            continue
                    except Exception as e:
                        logger.error(f"Error fetching chat {channel['chat_id']}: {e}")
                        continue

                    channel_info = await self.get_channel_info(channel["chat_id"])
                    info = (
                        await self.get_user_info(channel_info.get("admin_id"))
                        if channel_info and channel_info.get("admin_id")
                        else await self.get_user_info_by_channel_id(channel["chat_id"])
                    )

                    if not info:
                        logger.error(
                            f"No user info found for channel {channel['chat_id']}"
                        )
                        continue
                except Exception as e:
                    logger.error(
                        f"Error getting user info and channel info for {channel['chat_id']}: {e}"
                    )
                    continue

                scheduler_start_time = channel.get("scheduler_start_time")
                if scheduler_start_time:
                    if isinstance(scheduler_start_time, str):
                        scheduler_start_time = parse(scheduler_start_time).astimezone(
                            timezone.utc
                        )
                    elif scheduler_start_time.tzinfo is None:
                        scheduler_start_time = scheduler_start_time.replace(
                            tzinfo=timezone.utc
                        )
                    else:
                        scheduler_start_time = scheduler_start_time.astimezone(
                            timezone.utc
                        )

                    if scheduler_start_time <= now_utc:
                        try:
                            if info:
                                logger.debug(
                                    f"Removing users on channel {channel['chat_id']} at {now_utc}"
                                )
                                admin_id = info.get("admin_id")
                                try:
                                    await self.remove_users(chat, admin_id, "inactive")
                                except Exception as e:
                                    logger.error(f"Error removing users: {e}")
                                    await self.notify_admin_of_error(
                                        admin_id,
                                        f"Error removing inactive users from {chat.title}: {e}",
                                    )
                                ad_label, ad_url = await self.get_ad_details(
                                    channel["chat_id"]
                                )
                                buttons = []
                                if ad_label and ad_url:
                                    buttons.extend(
                                        await self.create_ad_buttons(
                                            ad_label, ad_url, chat_id=channel["chat_id"]
                                        )
                                    )
                                else:
                                    buttons.append(
                                        [
                                            Button.url(
                                                self.ad_button_text, self.ad_button_url
                                            )
                                        ]
                                    )
                                global_ads = await self.get_global_ad_details()
                                if global_ads:
                                    for ad in global_ads:
                                        buttons.extend(
                                            await self.create_ad_buttons(
                                                ad[0],  # ad_label
                                                ad[1],  # ad_url
                                                is_global=True,
                                                chat_id=channel["chat_id"],
                                            )
                                        )
                                message = await self.client.send_message(
                                    chat,
                                    "Inactive users have been removed.",
                                    parse_mode="HTML",
                                    buttons=buttons,
                                )
                                await self.client.pin_message(
                                    chat, message, notify=True
                                )
                                scheduler_start_time = channel_info.get(
                                    "scheduler_start_time"
                                )
                                new_start_time = now_utc + timedelta(
                                    seconds=channel_info.get("inactivity_duration", 0)
                                )
                                self.channels_collection.update_one(
                                    {"_id": channel["_id"]},
                                    {"$set": {"scheduler_start_time": new_start_time}},
                                )
                                self.invalidate_channel_cache(channel.get("chat_id"))
                                self.engaged_users_collection.delete_many(
                                    {"chat_id": channel.get("chat_id")}
                                )
                            else:
                                logger.error(
                                    f"No admin found for channel {channel['chat_id']}"
                                )
                        except Exception as e:
                            logger.error(
                                f"Error handling inactivity for channel {channel['chat_id']}: {str(e)}"
                            )
                            if "CHAT_SEND_PLAIN_FORBIDDEN" in str(
                                e
                            ) or "GetChannelsRequest" in str(e):
                                admin_id = info.get("admin_id") if info else None
                                new_start_time = now_utc + timedelta(seconds=HOURS_1)
                                self.channels_collection.update_one(
                                    {"_id": channel["_id"]},
                                    {"$set": {"scheduler_start_time": new_start_time}},
                                )
                                self.invalidate_channel_cache(channel["chat_id"])
                                start_time_utc = (
                                    new_start_time.astimezone(timezone.utc)
                                    if new_start_time.tzinfo
                                    else new_start_time.replace(tzinfo=timezone.utc)
                                )
                                removal_time_str = start_time_utc.strftime(
                                    "%I:%M %p (UTC)"
                                )
                                if admin_id:
                                    await self.notify_admin_of_error(
                                        admin_id,
                                        f"Error: Unable to remove inactive users from {chat.title}. "
                                        f"The bot lacks permission to send messages in the channel. "
                                        f"The new removal time has been updated to {removal_time_str} "
                                        f"and will be removed exactly at that time.",
                                    )
        except Exception as e:
            logger.error(f"Error handling inactive removal: {e}")

    async def fetch_and_handle_notifications_and_removal(self):
        try:
            now_utc = datetime.now(timezone.utc)

            notification_channels = list(
                self.channels_collection.find(
                    {
                        "is_active": True,
                        "$or": [
                            {"notification_start_time": {"$exists": True, "$ne": None}},
                            {"notification_interval": {"$exists": True, "$ne": None}},
                        ],
                    }
                )
            )

            removal_channels = list(
                self.channels_collection.find(
                    {
                        "is_active": True,
                        "scheduled_inactive_removal": True,
                        "scheduler_start_time": {"$exists": True, "$ne": None},
                    }
                )
            )

            if notification_channels:
                await self.handle_notifications(notification_channels, now_utc)
                await self.handle_pre_engagement_notifications(
                    notification_channels, now_utc
                )

            if removal_channels:
                await self.handle_inactive_removal(removal_channels, now_utc)

        except Exception as e:
            logger.error(f"Error fetching and handling notifications and removal: {e}")

    async def scheduler_loop(self):
        interval = 30
        last_verification_time = datetime.now(timezone.utc)
        VERIFICATION_INTERVAL = timedelta(hours=1)

        while not self.stop_event.is_set():
            loop_start_time = time.time()
            now_utc = datetime.now(timezone.utc)

            try:
                if now_utc - last_verification_time >= VERIFICATION_INTERVAL:
                    await self.verify_active_channels()
                    last_verification_time = now_utc

                await self.fetch_and_handle_notifications_and_removal()
                await self.refresh_admin_cache()

                try:
                    self.daily_engagement_collection.delete_many(
                        {"reset_time": {"$lt": now_utc}}
                    )
                except Exception as e:
                    logger.error(f"Error cleaning up daily engagement records: {e}")

            except Exception as e:
                logger.error(f"Error in scheduler loop: {e}")

            processing_time = time.time() - loop_start_time
            sleep_time = max(0, interval - processing_time)

            if sleep_time > 0:
                try:
                    await asyncio.wait_for(self.stop_event.wait(), timeout=sleep_time)
                except asyncio.TimeoutError:
                    pass
            else:
                logger.warning(
                    f"Scheduler loop took longer than {interval} seconds to complete"
                )

    async def start_scheduler(self):
        try:
            if self.scheduler_initialized:
                return
            self.scheduler_initialized = True
            self.scheduler_task = asyncio.create_task(self.scheduler_loop())
            logger.debug("SCHEDULER TASK STARTED RUNNING")
        except Exception as e:
            logger.error(f"Error starting scheduler: {e}")

    async def count_inactive_users(self, chat):
        try:
            participants = await self.get_participants_safe(chat)
            inactive_users = await self.fetch_inactive_users(
                participants, chat, daily=True
            )
            return len(inactive_users), inactive_users
        except Exception as e:
            logger.error(f"Error counting inactive users: {e}")
            return 0, []

    async def count_and_list_category_users(
        self, chat, category, inactivity_duration=None
    ):
        try:
            participants = await self.get_participants_safe(chat)
            admin_ids = await self.get_admin_bot_ids(chat)
            admin_ids.add(self.bot_user_id)
            users_to_remove = []

            if category == "inactive":
                now = datetime.now(timezone.utc)
                for participant in participants:
                    if participant.id in admin_ids:
                        continue

                    last_message = await self.client.get_messages(
                        chat, from_user=participant.id, limit=1
                    )
                    if last_message:
                        last_message_date = last_message[0].date
                        if (
                            now - last_message_date
                        ).total_seconds() > inactivity_duration.total_seconds():
                            users_to_remove.append(participant)
                    else:
                        users_to_remove.append(participant)
            else:
                for participant in participants:
                    if (
                        (category == "deleted" and participant.deleted)
                        or (category == "hidden" and not participant.username)
                        or (category == "bots" and participant.bot)
                        or (category == "scam" and participant.scam)
                        or (category == "fake" and participant.fake)
                    ):
                        if participant.id not in admin_ids:
                            users_to_remove.append(participant)

            count = len(users_to_remove)
            return count, users_to_remove
        except Exception as e:
            logger.error(f"Error counting category users: {e}")
            return 0, []

    async def handle_command(self, event):
        try:
            command = event.text.split()[0].lower()
            if command.startswith("/remove_"):
                category = command[8:]
                chat = await event.get_input_chat()
                user = await event.get_sender()
                count = await self.count_and_list_category_users(chat, category)
                if count > 0:
                    buttons = [
                        [
                            Button.inline(
                                "Yes, remove them",
                                f"confirmRemove_{category}_{chat.id}",
                            )
                        ],
                        [
                            Button.inline(
                                "No, cancel", f"cancelRemove_{category}_{chat.id}"
                            )
                        ],
                    ]
                    self.active_message = await self.client.send_message(
                        user,
                        f"There are {count} {category} users in {chat.title}. Are you sure you want to remove them?",
                        buttons=buttons,
                    )
                else:
                    self.active_message = self.active_message = (
                        await self.client.send_message(
                            user,
                            f"There are no {category} users in {chat.title}.",
                            buttons=[Button.inline("Back", "back".encode())],
                        )
                    )
        except Exception as e:
            logger.error(f"Error handling command: {e}")

    async def handle_custom_message_input(self, event):
        user = await event.get_sender()
        chat_id = self.temp_data.get("chat_id")
        custom_message = event.text.strip()

        channel_info = await self.get_channel_info(chat_id)
        image_url = channel_info.get("custom_ping_image_url")

        await self.set_custom_ping_message_and_image(
            user.id, chat_id, custom_message, image_url
        )
        self.states[user.id] = State.IDLE
        self.temp_data.pop("chat_id")

    async def handle_filter_command(self, event):
        try:
            args = event.text.split(None, 2)
            if len(args) < 3:
                await event.reply("Usage: /filter [filter_name] [content]")
                return

            user = await event.get_sender()
            chat = await event.get_chat()
            filter_name = args[1].lower()
            filter_content = args[2]

            is_media = False
            media_id = None
            if event.media:
                is_media = True
                if isinstance(event.media, InputMediaPhoto):
                    media_id = event.media.id
                    filter_content = event.file.name
                elif isinstance(event.media, InputMediaDocument):
                    media_id = event.media.id
                    filter_content = event.file.name

            if await self.add_filter(
                chat.id, filter_name, filter_content, is_media, media_id
            ):
                await event.reply(
                    f"Filter '{filter_name}' has been added successfully."
                )
            else:
                await event.reply("Failed to add the filter. Please try again.")
        except Exception as e:
            logger.error(f"Error handling filter command: {e}")
            await event.reply(
                "An error occurred while processing your command. Please try again."
            )

    async def handle_remove_filter_command(self, event):
        try:
            args = event.text.split(None, 1)
            if len(args) < 2:
                await event.reply("Usage: /removefilter [filter_name]")
                return

            user = await event.get_sender()
            chat = await event.get_chat()
            filter_name = args[1].lower()

            if await self.remove_filter(chat.id, filter_name):
                await event.reply(
                    f"Filter '{filter_name}' has been removed successfully."
                )
            else:
                await event.reply(
                    f"Filter '{filter_name}' not found or could not be removed."
                )
        except Exception as e:
            logger.error(f"Error handling remove filter command: {e}")
            await event.reply(
                "An error occurred while processing your command. Please try again."
            )

    async def handle_list_filters_command(self, event):
        try:
            user = await event.get_sender()
            chat = await event.get_chat()
            filters = await self.list_filters(chat.id)

            if filters:
                filters_list = "\n".join(filters)
                await event.reply(f"Active filters in this chat:\n\n{filters_list}")
            else:
                await event.reply("There are no active filters in this chat.")
        except Exception as e:
            logger.error(f"Error handling list filters command: {e}")
            await event.reply(
                "An error occurred while processing your command. Please try again."
            )

    async def check_and_respond_to_filter(self, event):
        try:
            chat = await event.get_chat()
            message_text = event.text.lower() if event.text else ""

            filters = self.filters_collection.find({"chat_id": chat.id})
            for filter_item in filters:
                if filter_item["filter_name"] in message_text:
                    if filter_item["is_media"]:
                        # Handle media filters
                        media = await self.client.get_messages(
                            chat.id, ids=filter_item["media_id"]
                        )
                        if media:
                            await self.client.send_file(
                                chat, file=media, caption=filter_item["filter_content"]
                            )
                    else:
                        # Handle text filters
                        await self.client.send_message(
                            chat, filter_item["filter_content"]
                        )
                    break
        except Exception as e:
            logger.error(f"Error checking and responding to filter: {e}")

    async def handle_message(self, event):
        """Handles incoming messages with spam moderation and command processing"""
        try:
            user = await event.get_sender()
            chat = await event.get_input_chat()
            state = self.states.get(user.id, State.IDLE)

            # Handle group/channel messages first
            if event.is_group or event.is_channel:
                chat_id = await self.get_chat_id(chat)
                if not chat_id:
                    return

                if not await self.validate_bot_permissions(chat_id):
                    return

                await self.handle_spam_moderation(event, user, chat_id)
                await self.handle_track_engagement(chat, event, user)

            # Handle commands
            if event.raw_text:
                if event.raw_text.startswith("/cancel"):
                    await self.handle_cancel_command(user, state)
                    return

                if event.raw_text.startswith("/"):
                    await self.handle_commands(event)
                    return

            # Handle state-specific processing
            if state != State.IDLE:
                await self.handle_state_processing(state, event)
                return  # Don't process as GPT chat if in a non-IDLE state

            # Only handle GPT chat if in IDLE state and message is valid
            if state == State.IDLE and self.is_valid_private_message(event):
                await self.handle_openai_chat(event, user)

        except Exception as e:
            logger.error(f"Error handling message: {e}")

    async def get_chat_id(self, chat):
        """Extracts chat ID from input chat"""
        if isinstance(chat, (InputPeerChannel, InputPeerChat)):
            return chat.channel_id if hasattr(chat, "channel_id") else chat.chat_id
        logger.warning(f"Unexpected chat type: {type(chat)}")
        return None

    async def validate_bot_permissions(self, chat_id):
        """Validates bot has required permissions"""
        has_permissions = await self.check_bot_permissions(chat_id)
        if not has_permissions:
            return False
        return True

    async def handle_spam_moderation(self, event, user, chat_id):
        """Handles spam moderation for messages"""
        channel = await self.get_channel_info(chat_id)
        spam_settings = channel.get("spam_settings", {})

        if spam_settings.get("enabled", False) and event.raw_text:
            # Ignore admins and bots entirely for spam removal
            admin_bot_ids = await self.get_admin_bot_ids(event.chat)
            is_sender_admin_or_bot = user.id in admin_bot_ids or getattr(
                user, "bot", False
            )
            if is_sender_admin_or_bot:
                return
            await self.process_spam_check(event, user, chat_id, spam_settings)

    async def process_spam_check(self, event, user, chat_id, spam_settings):
        """Processes spam check for a message in real-time"""
        spam_analysis_result = await self.spam_filter.analyze_message(event.raw_text)

        if spam_analysis_result.is_ad:
            logger.info(
                f"Spam detected from user {user.id} in chat {chat_id}: {event.raw_text}"
            )
            try:

                await self.delete_message_safely(event.chat, event.message.id)
                logger.info(
                    f"Deleted spam message {event.message.id} from user {user.id}"
                )

                current_violations = await self.get_user_violations(user.id, chat_id)
                new_violations = current_violations + 1
                logger.info(
                    f"User {user.id} violations: {current_violations} -> {new_violations}"
                )

                await self.update_user_violations(user.id, chat_id, new_violations)

                max_violations = spam_settings.get("max_violations", 3)
                action_taken = None
                if new_violations >= max_violations:
                    action = spam_settings.get("action", "warn")
                    logger.info(
                        f"Violation threshold ({max_violations}) reached for user {user.id}. Taking action: {action}"
                    )
                    await self.take_spam_action(
                        user.id, chat_id, action, event.raw_text
                    )
                    action_taken = action
                else:
                    logger.info(
                        f"User {user.id} violations ({new_violations}) below threshold ({max_violations})."
                    )

                chatgpt_result = ChatGPTSpamAnalysis(
                    is_ad=False, confidence=0.0, reason="N/A", detected_patterns=[]
                )
                if (
                    spam_settings.get("sensitivity", "medium") == "high"
                ):  # Or based on spam_filter result
                    pass  # Add logic to get chatgpt_result if needed

                await self.flag_suspected_ad(
                    user_id=user.id,
                    chat_id=chat_id,
                    message_text=event.raw_text,
                    chatgpt_result=chatgpt_result,
                    spam_analysis=spam_analysis_result,
                )

            except FloodWaitError as fwe:
                logger.warning(f"Spam processing hit FloodWait: {fwe.seconds}s")
                await asyncio.sleep(fwe.seconds)
            except ChatAdminRequiredError:
                logger.error(
                    f"Bot needs admin rights in chat {chat_id} to moderate spam."
                )
            except Exception as e:
                logger.error(
                    f"Error during real-time spam processing: {e}", exc_info=True
                )

    async def handle_cancel_command(self, user, state):
        """Handles /cancel command"""
        cancellable_states = {
            State.AWAITING_CUSTOM_PING,
            State.AWAITING_CUSTOM_MESSAGE,
            State.AWAITING_AD_LABEL,
            State.AWAITING_AD_URL,
            State.AWAITING_GLOBAL_MESSAGE,
            State.AWAITING_SCHEDULER_INPUT,
            State.AWAITING_NOTIFICATION_INPUT,
            State.AWAITING_SEARCH_PHRASE,
        }

        if state in cancellable_states:
            self.states[user.id] = State.IDLE
            if hasattr(self, "temp_data"):
                # Remove any user-scoped temp data safely
                self.temp_data.pop(user.id, None)
                self.temp_data.pop("chat_id", None)
            await self.client.send_message(user.id, "Operation cancelled.")

    async def handle_commands(self, event):
        """Handles bot commands"""
        if event.is_private:
            if event.text.startswith("/filter"):
                await self.handle_filter_command(event)
            elif event.text.startswith("/removefilter"):
                await self.handle_remove_filter_command(event)
            elif event.text.startswith("/filters"):
                await self.handle_list_filters_command(event)
            elif event.text.startswith("/verifypayment"):
                await self.handle_verifypayment_command(event)

    async def handle_track_engagement(self, chat, event, user):
        """Tracks user engagement in channels/groups"""
        if hasattr(chat, "channel_id"):
            chat_id = chat.channel_id
            if event.is_channel or event.is_group:
                channel = await self.fetch_chat_entity(chat_id)
                if not channel.broadcast:
                    await self.handle_user_engagement(chat_id, user.id)

    async def handle_state_processing(self, state, event):
        """Handles state-specific message processing"""
        user = await event.get_sender()
        state_handlers = {
            State.AWAITING_SEARCH_PHRASE: self.process_search,
            State.AWAITING_CUSTOM_PING: self.handle_custom_ping_input,
            State.AWAITING_CUSTOM_MESSAGE: self.handle_custom_message_input,
            State.AWAITING_AD_LABEL: self.handle_ad_label_input,
            State.AWAITING_AD_URL: self.handle_ad_url_input,
            State.AWAITING_GLOBAL_MESSAGE: self.process_global_message_content_and_initiate_broadcast,
            State.AWAITING_SCHEDULER_INPUT: self.handle_scheduler_input,
            State.AWAITING_NOTIFICATION_INPUT: self.handle_notification_input,
            State.AWAITING_STARKNET_TX_HASH: lambda e: self.handle_starknet_tx_hash_input(
                e, user
            ),
        }

        if state in state_handlers:
            await state_handlers[state](event)
        # Only check for filter triggers if the message is explicitly meant to trigger a filter
        # and not for every message in a group/channel
        elif event.fwd_from and event.is_private:
            await self.handle_forwarded_message(event)

    def is_valid_private_message(self, event):
        """Checks if message is valid for OpenAI chat"""
        user_id = event.sender_id
        state = self.states.get(user_id, State.IDLE)

        # Don't process as chat if user is in any awaiting state
        if state != State.IDLE:
            return False

        return (
            event.is_private
            and not event.media
            and event.raw_text
            and event.sender_id != self.bot_user_id
        )

    async def handle_openai_chat(self, event, user):
        try:
            if not hasattr(self, "chat_histories"):
                self.chat_histories = {}

            chat_history = self.chat_histories.get(user.id, [])

            system_msg = {
                "role": "system",
                "content": (
                    "Please respond helpfully and professionally, with "
                    "detailed answers of at least 50 words that demonstrate "
                    "your expertise. Make sure the response is not a copy "
                    "of the previous messages. "
                    "Only if needed, search the web for the latest information on the topic."
                ),
            }

            messages = [system_msg] + chat_history
            messages.append({"role": "user", "content": event.raw_text})

            completion = llm.chat.completions.create(
                model="gpt-4o-mini-search-preview",
                messages=messages,
                max_tokens=500,
            )

            response = completion.choices[0].message.content
            citations = completion.choices[0].message.annotations

            # Add citations to response if available
            if citations:
                citation_text = "\n\nSources:\n"
                for citation in citations:
                    if citation.type == "url_citation":
                        citation_text += (
                            f"- {citation.url_citation.title}: "
                            f"{citation.url_citation.url}\n"
                        )
                response += citation_text

            text, entities = CustomMarkdown.parse(response)

            chat_history.append({"role": "user", "content": event.raw_text})
            chat_history.append({"role": "assistant", "content": response})

            if len(chat_history) > 10:
                chat_history = chat_history[-10:]

            self.chat_histories[user.id] = chat_history

            await event.reply(text, formatting_entities=entities)

        except OpenAIError as e:
            logger.error(f"OpenAI API error: {e}")
            await event.reply(
                "I apologize, but I'm having trouble processing your "
                "request. Please try again later."
            )

    async def handle_forwarded_message(self, event):
        fwd_header = event.fwd_from
        if isinstance(fwd_header.from_id, PeerChannel):
            chat_id = fwd_header.from_id.channel_id
        elif isinstance(fwd_header.from_id, PeerUser):
            await self.client.send_message(
                event.chat_id,
                "This message was forwarded from a private conversation and does not provide channel details.",
            )
            return
        else:
            await self.client.send_message(
                event.chat_id,
                "Unable to determine the source of the forwarded message.",
            )
            return

        if isinstance(fwd_header, MessageFwdHeader):
            channel = await self.fetch_chat_entity(chat_id)
            user_id = event.sender_id
            user = await self.fetch_chat_entity(user_id)
            chat_participants = await self.get_participants_safe(channel)
            participants_count = len(chat_participants)

            logger.debug(
                f"Channel title: {channel.title if hasattr(channel, 'title') else 'No Title'}"
            )
            logger.debug(f"User ID of the forwarder: {user_id}")
            logger.debug(
                f"User name: {user.username if hasattr(user, 'username') else 'No Username'}"
            )
            logger.debug(f"Total participants in chat: {participants_count}")

            self.channels_collection.update_one(
                {"chat_id": chat_id},
                {
                    "$set": {
                        "chat_id": chat_id,
                        "chat_title": (
                            channel.title if hasattr(channel, "title") else "No Title"
                        ),
                        "admin_id": user.id,
                        "chat_description": (
                            channel.about
                            if hasattr(channel, "about")
                            else "No description"
                        ),
                        "chat_type": ("group" if channel.megagroup else "channel"),
                        "participants_count": participants_count,
                        "is_active": True,
                        "added_at": datetime.now(timezone.utc),
                        "username": (
                            channel.username if hasattr(channel, "username") else None
                        ),
                    }
                },
                upsert=True,
            )
            self.invalidate_channel_cache(chat_id)

            logger.debug(f"Channel {chat_id} information updated in the database.")

            self.info_collection.update_one(
                {"admin_id": user.id},
                {"$addToSet": {"channels": chat_id}},
                upsert=True,
            )
            self.invalidate_user_cache(user.id)

            logger.debug(f"User {user.id} channel list updated in the database.")

            await self.client.send_message(
                user,
                f"Bot detected in {channel.title if hasattr(channel, 'title') else 'No Title'} from your forwarded message.",
            )

            logger.debug(
                f"Notification sent to user {user.id} about bot detection in channel {chat_id}."
            )

    async def handle_message_edited(self, event):
        try:
            if event.reactions:
                user = await event.get_sender()
                chat = await event.get_chat()

                if hasattr(chat, "channel_id"):
                    chat_id = chat.channel_id
                    admin_ids = await self.get_admin_bot_ids(chat)

                    if user.id not in admin_ids:
                        await self.handle_user_engagement(chat_id, user.id)

        except Exception as e:
            logger.error(f"Error handling reaction: {e}")

    async def delete_message_safely(self, chat, message_id):
        try:
            await self.client.delete_messages(chat, [message_id])
        except Exception as e:
            logger.error(
                f"Failed to delete message {message_id} in chat {chat.id}: {e}"
            )

    async def send_payment_buttons(self, chat, user):
        try:
            buttons = [
                [
                    Button.inline(
                        f"💳 Pay with Crypto (OxaPay) - ${OxaPayAPI.ONE_TIME_RATE}",
                        f"payment_onetime_{chat.id}",
                    )
                ],
                [
                    Button.inline(
                        f"⚡ Pay with Starknet - ${StarknetPaymentAPI.ONE_TIME_RATE}",
                        f"starknet_payment_select_{chat.id}",
                    )
                ],
            ]
            message = (
                "🌟 **Choose Your Payment Method**\n\n"
                "Please proceed to payment to use BAE BOT services.\n"
                "One-time fee per Telegram server for unlimited use.\n\n"
                "💳 **OxaPay:** Traditional crypto payment\n"
                "⚡ **Starknet:** Ultra-low fees, fast confirmation\n\n"
                "Thank you for choosing BAE BOT!"
            )
            await self.client.send_message(
                user,
                message,
                buttons=buttons,
                parse_mode="markdown",
            )
        except Exception as e:
            logger.error(f"Error sending payment buttons: {e}")

    async def handle_setup(self, event):
        try:
            if event.action_message:
                chat = await event.get_chat()
                action = event.action_message.action

                if isinstance(action, MessageActionChatAddUser):
                    if self.bot_user_id in action.users:
                        user_id = event.action_message.from_id.user_id
                        user = await self.fetch_chat_entity(user_id)
                        participant = await self.client.get_permissions(chat, user)
                        if isinstance(
                            participant.participant,
                            (ChannelParticipantAdmin, ChannelParticipantCreator),
                        ):
                            chat_info = await self.fetch_chat_entity(chat.id)
                            chat_participants = await self.get_participants_safe(chat)
                            participants_count = len(chat_participants)

                            self.channels_collection.update_one(
                                {"chat_id": chat.id},
                                {
                                    "$set": {
                                        "chat_id": chat.id,
                                        "admin_id": user.id,
                                        "chat_title": (
                                            chat.title
                                            if hasattr(chat, "title")
                                            else "No Title"
                                        ),
                                        "chat_description": (
                                            chat_info.about
                                            if hasattr(chat_info, "about")
                                            else "No description"
                                        ),
                                        "chat_type": (
                                            "group" if chat.megagroup else "channel"
                                        ),
                                        "participants_count": participants_count,
                                        "is_active": True,
                                        "added_at": datetime.now(timezone.utc),
                                        "username": (
                                            chat_info.username
                                            if hasattr(chat_info, "username")
                                            else None
                                        ),
                                        "auto_removal_enabled": True,
                                    }
                                },
                                upsert=True,
                            )
                            self.invalidate_channel_cache(chat.id)

                            self.info_collection.update_one(
                                {"admin_id": user.id},
                                {"$addToSet": {"channels": chat.id}},
                                upsert=True,
                            )
                            self.invalidate_user_cache(user.id)

                            await self.client.send_message(
                                user,
                                f"Bot added to {chat.title if hasattr(chat, 'title') else 'No Title'} by {user.username}.",
                            )

                            chat = await self.fetch_chat_entity(chat.id)
                            # payment_status = OxaPayAPI.check_current_plan_status(
                            #     user.id, chat.id, self.payment_details_collection
                            # )
                            # if not payment_status["active"]:
                            #     await self.send_payment_buttons(chat, user)
                            await self.delete_message_safely(
                                chat, event.action_message.id
                            )
                    else:
                        chat_participants = await self.get_participants_safe(chat)
                        participants_count = len(chat_participants)
                        self.channels_collection.update_one(
                            {"chat_id": chat.id},
                            {"$set": {"participants_count": participants_count}},
                        )
                        self.invalidate_channel_cache(chat.id)
                        await self.delete_message_safely(chat, event.action_message.id)
                elif isinstance(action, MessageActionChatDeleteUser):
                    if action.user_id == self.bot_user_id:
                        self.channels_collection.update_one(
                            {"chat_id": chat.id}, {"$set": {"is_active": False}}
                        )
                        self.invalidate_channel_cache(chat.id)
                        await self.delete_message_safely(chat, event.action_message.id)
                    else:
                        await self.delete_message_safely(chat, event.action_message.id)
        except Exception as e:
            logger.error(f"Error handling setup: {e}")

    async def initialize_channel(self, event, user):
        try:
            channel = await event.get_chat()
            chat_info = await self.fetch_chat_entity(channel.id)
            chat_participants = await self.get_participants_safe(channel)
            participants_count = len(chat_participants)

            # Get the username
            username = chat_info.username if hasattr(chat_info, "username") else None

            existing_channel = await self.get_channel_info(channel.id)
            update_data = {
                "chat_id": channel.id,
                "chat_title": (
                    chat_info.title if hasattr(chat_info, "title") else "No Title"
                ),
                "chat_description": (
                    chat_info.about if hasattr(chat_info, "about") else "No description"
                ),
                "chat_type": (
                    "group"
                    if hasattr(chat_info, "megagroup") and chat_info.megagroup
                    else "channel"
                ),
                "participants_count": participants_count,
                "is_active": True,
                "username": username,
                "admin_id": user.id,
                "auto_removal_enabled": True,
            }

            if existing_channel:
                update_data["updated_at"] = datetime.now(timezone.utc)
            else:
                update_data["added_at"] = datetime.now(timezone.utc)

            self.channels_collection.update_one(
                {"chat_id": channel.id},
                {"$set": update_data},
                upsert=True,
            )
            self.invalidate_channel_cache(channel.id)

            self.info_collection.update_one(
                {"admin_id": user.id},
                {"$addToSet": {"channels": channel.id}},
                upsert=True,
            )
            self.invalidate_user_cache(user.id)

            # Use the username in the message if available
            channel_identifier = f"@{username}" if username else chat_info.title
            await self.client.send_message(user, f"Bot added to {channel_identifier}.")
            bot_added_message = await event.reply(
                "Please continue this chat in private.",
                buttons=[
                    [
                        Button.url(
                            "Chat with me",
                            url=f"https://t.me/{self.bot_username}?start",
                        )
                    ]
                ],
            )

            # payment_status = OxaPayAPI.check_current_plan_status(
            #     user.id, channel.id, self.payment_details_collection
            # )
            # if not payment_status["active"]:
            #     await self.send_payment_buttons(channel, user)

            await self.delete_message_safely(channel, event.message.id)

            # Log the retrieved information
            logger.info(
                f"Channel initialized: ID={channel.id}, Title={chat_info.title}, Username={username}"
            )

        except Exception as e:
            logger.error(f"Error initializing channel: {e}")

    async def prompt_private_chat(self, user):
        try:
            await self.client.send_message(
                user,
                "Please continue this chat in private.",
                buttons=[
                    [
                        Button.url(
                            "Chat with me",
                            url=f"https://t.me/{self.bot_username}?start",
                        )
                    ]
                ],
            )
        except Exception as e:
            logger.error(f"Error prompting private chat: {e}")

    async def handle_user_channels(self, user, user_record):
        try:
            channel_ids = user_record.get("channels", [])
            if not channel_ids:
                if self.active_message is not None:
                    await self.active_message.edit(
                        "You do not have any channels where the bot is added as an administrator. Please add this bot to any of your channels and make it an admin.",
                        buttons=[[Button.inline("Back", "back".encode())]],
                    )
                else:
                    self.active_message = await self.client.send_message(
                        user,
                        "You do not have any channels where the bot is added as an administrator. Please add this bot to any of your channels and make it an admin.",
                        buttons=[[Button.inline("Back", "back".encode())]],
                    )
                return

            admin_channels = []
            for channel_id in channel_ids:
                channel_info = await self.get_channel_info(channel_id)
                if channel_info and channel_info.get("is_active", False):
                    admin_channels.append(channel_info)

            if not admin_channels:
                if self.active_message is not None:
                    await self.active_message.edit(
                        "None of the channels where you added this bot as an administrator are active. Please check the channel settings or add the bot to other active channels.",
                        buttons=[[Button.inline("Back", "back".encode())]],
                    )
                else:
                    self.active_message = await self.client.send_message(
                        user,
                        "None of the channels where you added this bot as an administrator are active. Please check the channel settings or add the bot to other active channels.",
                        buttons=[[Button.inline("Back", "back".encode())]],
                    )
                return

            buttons = [
                [
                    Button.inline(
                        channel.get("chat_title", "Unknown Channel"),
                        f"channel_{channel.get('chat_id', 'unknown')}".encode(),
                    )
                ]
                for channel in admin_channels
            ]
            buttons.append(
                [Button.inline("Active Server Settings", f"about_{user.id}".encode())]
            )
            buttons.append(
                [
                    Button.inline(
                        "How to Command Bae Bot", f"howToCommand_{user.id}".encode()
                    )
                ]
            )
            buttons.append(
                [Button.inline("About Bae Bot", f"aboutBae_{user.id}".encode())]
            )

            if self.active_message is not None:
                await self.active_message.edit(text="Your Servers:", buttons=buttons)
                self.active_message = None
            else:
                await self.client.send_message(user, "Your Servers:", buttons=buttons)
        except Exception as e:
            logger.error(f"Error handling user channels: {e}")

    async def handle_start(self, event):
        try:
            user = await event.get_sender()
            self.active_message = None
            if event.is_group or event.is_channel:
                if "start" in event.raw_text:
                    await self.initialize_channel(event, user)
                else:
                    await self.prompt_private_chat(user)
                return

            user_record = await self.get_user_info(user.id)
            if not user_record:
                user_record = {
                    "admin_id": user.id,
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "phone": user.phone,
                    "created_at": datetime.now(timezone.utc),
                    "last_active": datetime.now(timezone.utc),
                    "channels": [],
                }
                self.info_collection.insert_one(user_record)

            buttons = []
            buttons.append([Button.inline("Enter Ops Console", "enterBaeBot".encode())])
            buttons.append(
                [
                    Button.inline(
                        "How to Command Bae Bot", f"howToCommand_{user.id}".encode()
                    )
                ]
            )
            buttons.append(
                [Button.inline("About Bae Bot", f"aboutBae_{user.id}".encode())]
            )
            buttons.append([Button.inline("Chat With Bae Gpt", "chatWithBae".encode())])

            if str(user.id) == SUPER_ADMIN_ID:
                buttons.append(
                    [
                        Button.inline(
                            "Add Global Adspace", f"addGlobalAdSpace_{user.id}".encode()
                        ),
                        Button.inline(
                            "Manage Adspaces", f"manageGlobalAds_{user.id}".encode()
                        ),
                    ]
                )
                buttons.append(
                    [
                        Button.inline(
                            "Send Global Message",
                            f"sendGlobalMessage_{user.id}".encode(),
                        ),
                        Button.inline(
                            "View Global Messages",
                            f"viewGlobalMessages_{user.id}".encode(),
                        ),
                    ]
                )

            # Try to get cached/fresh bot profile photo
            profile_photo = await self.get_bot_profile_photo()

            if profile_photo:
                await self.client.send_file(
                    user.id,
                    profile_photo,
                    caption="<b>Welcome to Bae Bot</b>",
                    parse_mode="HTML",
                    buttons=buttons,
                )
            else:
                # Fallback to local image
                try:
                    await self.client.send_file(
                        user.id,
                        "Bae.jpeg",
                        caption="<b>Welcome to Bae Bot</b>",
                        parse_mode="HTML",
                        buttons=buttons,
                    )
                except Exception as e:
                    logger.error(f"Error sending local image: {e}")
                    # If even local image fails, send text-only message
                    await self.client.send_message(
                        user.id,
                        "<b>Welcome to Bae Bot</b>",
                        parse_mode="HTML",
                        buttons=buttons,
                    )

            self.temp_data[user.id] = user_record

        except Exception as e:
            logger.error(f"Error handling start: {e}")

    async def show_actions(self, event, chat_id):
        try:
            # Convert chat_id to int to ensure compatibility
            chat_id = int(chat_id)
            chat = await self.fetch_chat_entity(chat_id)
            if not chat:
                await event.answer("Channel not found")
                return

            channel = await self.get_channel_info(chat_id)
            if not channel:
                await event.answer("Channel info not found")
                return

            spam_settings = channel.get("spam_settings", self.default_spam_settings)
            schedule_enabled = channel.get("scheduled_inactive_removal", False)
            ad_label, ad_url = await self.get_ad_details(chat_id)

            buttons = [
                [
                    Button.inline(
                        f"{'Configure' if schedule_enabled else 'Set'} Notification Interval",
                        f"notificationInput_{chat_id}".encode(),
                    ),
                ],
                [
                    Button.inline(
                        "Set Custom Notify Message",
                        f"ping_custom_{chat_id}".encode(),
                    )
                ],
                [
                    Button.inline(
                        (
                            "Remove Adspace"
                            if ad_label and ad_url
                            else "Customize Adspace"
                        ),
                        f"{'removeRentedAd' if ad_label and ad_url else 'rentAd'}_{chat_id}".encode(),
                    )
                ],
                [
                    Button.inline(
                        f"{'Disable' if spam_settings['enabled'] else 'Enable'} Spam Detection",
                        f"toggleSpam_{chat_id}".encode(),
                    )
                ],
            ]

            # if spam_settings["enabled"]:
            #     buttons.append(
            #         [
            #             Button.inline(
            #                 f"Spam Settings ({spam_settings['action'].title()}, {spam_settings['max_violations']} strikes)",
            #                 f"spamSettings_{chat_id}".encode(),
            #             )
            #         ]
            #     )

            buttons.extend(
                [
                    [
                        Button.inline(
                            "Check Inactive Users", f"checkInactive_{chat_id}".encode()
                        ),
                    ],
                    [
                        Button.inline(
                            "Sweep Deleted Accounts",
                            f"checkDeleted_{chat_id}".encode(),
                        ),
                    ],
                    [
                        Button.inline(
                            "View Top Users", f"viewTopUsers_{chat_id}".encode()
                        ),
                    ],
                    [
                        Button.inline("Back", "back".encode()),
                    ],
                ]
            )

            await event.edit("Choose an action:", buttons=buttons)
        except Exception as e:
            logger.error(f"Error showing actions: {e}")
            await event.answer("An error occurred while showing actions.")

    async def handle_about_user(self, user):
        try:
            user_info = await self.get_user_info(user.id)
            if not user_info:
                logger.error(f"No active user info found for user ID: {user.id}")
                await self.safe_send_message(
                    user.id, "User information not found. Please try /start again."
                )
                return

            channel_ids = user_info.get("channels", [])
            channels = [
                await self.get_channel_info(channel_id)
                for channel_id in channel_ids
                if (await self.get_channel_info(channel_id)).get("is_active", False)
            ]

            about_message = (
                f"**👤 User Details:**\n\n"
                f"**Username:** `{user_info.get('admin_username', 'N/A')}`\n\n"
            )

            buttons = []

            if channels:
                about_message += "**📺 Channels:**\n\n"
                for channel in channels:
                    payment_info = self.payment_details_collection.find_one(
                        {"admin_id": user.id, "channel_id": channel["chat_id"]}
                    )

                    # Enhanced payment status with Starknet support
                    if payment_info and payment_info.get("status") == "active":
                        payment_method = payment_info.get("payment_method", "oxapay")
                        payment_type = payment_info.get("payment_type", "N/A")

                        if payment_method == "starknet":
                            token = payment_info.get("token_type", "Unknown")
                            amount = payment_info.get("amount_crypto", 0)
                            tx_hash = payment_info.get("tx_hash")
                            payment_status = (
                                f"Active ({payment_type}) via Starknet ({token})"
                            )

                            if tx_hash:
                                explorer_link = (
                                    self.starknet_payment.get_transaction_explorer_link(
                                        tx_hash
                                    )
                                )
                                payment_status += (
                                    f"\n**TX:** [View on Starkscan]({explorer_link})"
                                )
                        else:
                            payment_status = f"Active ({payment_type}) via OxaPay"
                    else:
                        payment_status = "Inactive"

                    scheduling_status = (
                        "Enabled"
                        if channel.get("scheduled_inactive_removal")
                        else "Disabled"
                    )
                    notification_interval_seconds = channel.get(
                        "notification_interval", 0
                    )
                    inactivity_duration_hours = (
                        channel.get("inactivity_duration") or 0
                    ) / 3600

                    about_message += (
                        f"**Channel Name:** {channel.get('chat_title', 'Unknown Channel')}\n"
                        f"**Payment Status:** {payment_status}\n"
                        f"**Scheduling Removal:** {scheduling_status}\n"
                        f"**Active on Channel:** {'✅' if channel.get('is_active', False) else '❌'}\n"
                    )

                    if notification_interval_seconds > 0:
                        about_message += self.format_notification_interval(
                            notification_interval_seconds
                        )
                    else:
                        about_message += "**Notification Interval:** Not set\n"

                    if scheduling_status == "Enabled":
                        about_message += self.format_inactivity_duration(
                            inactivity_duration_hours
                        )
                    else:
                        about_message += "**Inactivity Threshold:** Not set\n"

                    # if payment_status == "Inactive":
                    #     buttons.append(
                    #         [
                    #             Button.inline(
                    #                 f"One time fee - ${OxaPayAPI.ONE_TIME_RATE}",
                    #                 f"payment_onetime_{channel['chat_id']}",
                    #             )
                    #         ]
                    #     )

                    ad_label, ad_url = await self.get_ad_details(channel["chat_id"])
                    if ad_label or ad_url:
                        about_message += (
                            f"**Ad Label:** {ad_label}\n" f"**Ad URL:** {ad_url}\n"
                        )
                    global_ads = await self.get_global_ad_details()
                    if global_ads and user.id == SUPER_ADMIN_ID:
                        for ad in global_ads:
                            about_message += (
                                f"**Global Ad Label:** {ad[0]}\n"
                                f"**Global Ad URL:** {ad[1]}\n"
                            )

                    ad_space = self.ad_spaces_collection.find_one(
                        {"chat_id": channel["chat_id"]}
                    )
                    if ad_space:
                        total_clicks = ad_space.get("total_clicks", 0)
                        about_message += f"**Ad Clicks:** {total_clicks}\n"

                    global_ad_space = self.ad_spaces_collection.find_one(
                        {"is_global": True, "rented_by": int(SUPER_ADMIN_ID)}
                    )
                    if global_ad_space and user.id == SUPER_ADMIN_ID:
                        global_clicks = global_ad_space.get("total_clicks", 0)
                        about_message += f"**Global Ad Clicks:** {global_clicks}\n"

                    about_message += "\n"

            else:
                about_message += "**No channels associated with this user.**\n"

            buttons.append([Button.inline("Back", "back".encode())])
            await self.safe_send_or_edit_message(user.id, about_message, buttons)

        except Exception as e:
            logger.error(f"Error handling about: {e}", exc_info=True)
            await self.safe_send_message(
                user.id,
                "An error occurred while fetching your information. Please try again later.",
            )

    def format_notification_interval(self, seconds):
        if seconds < 3600:
            return f"**Notification Interval:** {seconds // 60} minutes\n"
        elif seconds == 3600:
            return "**Notification Interval:** 1 hour\n"
        else:
            return f"**Notification Interval:** {seconds / 3600:.2f} hours\n"

    def format_inactivity_duration(self, hours):
        if hours >= 24:
            days = int(hours // 24)
            remaining_hours = hours % 24
            if remaining_hours == 0:
                return f"**Inactivity Threshold:** {days} {'day' if days == 1 else 'days'}\n"
            else:
                return f"**Inactivity Threshold:** {days} {'day' if days == 1 else 'days'} and {remaining_hours:.1f} hours\n"
        else:
            return f"**Inactivity Threshold:** {hours:.1f} hours\n"

    async def safe_send_or_edit_message(self, user_id, message, buttons):
        try:
            if self.active_message:
                await self.active_message.edit(
                    message,
                    parse_mode="Markdown",
                    buttons=buttons,
                    link_preview=False,
                )
            else:
                await self.client.send_message(
                    user_id,
                    message,
                    parse_mode="Markdown",
                    buttons=buttons,
                    link_preview=False,
                )
        except Exception as e:
            logger.error(f"Error sending/editing message: {e}", exc_info=True)
            await self.safe_send_message(
                user_id,
                "An error occurred while displaying your information. Please try again later.",
            )

    async def download_telegram_media(self, photo, file_extension):
        try:
            file = await self.client.download_media(photo, file=bytes)
            if not file:
                logger.error("Failed to download media")
                return None

            file_name = f"temp_{photo.id}{file_extension}"
            async with aiofiles.open(file_name, "wb") as out_file:
                await out_file.write(file)
            return file_name
        except Exception as e:
            logger.error(f"Error downloading Telegram media: {e}")
            return None

    async def handle_custom_ping_input(self, event):
        user = await event.get_sender()
        chat_id = self.temp_data.get("chat_id")

        if event.media and (
            isinstance(event.media, MessageMediaPhoto)
            or isinstance(event.media, MessageMediaDocument)
        ):
            try:
                if isinstance(event.media, MessageMediaPhoto):
                    photo = event.media.photo
                    file_extension = ".jpg"
                    file_size = max(
                        size.size for size in photo.sizes if hasattr(size, "size")
                    )
                elif isinstance(event.media, MessageMediaDocument):
                    document = event.media.document
                    mime_type = document.mime_type
                    file_size = document.size
                    if mime_type == "image/gif":
                        photo = document
                        file_extension = ".gif"
                    elif mime_type.startswith("video/"):
                        photo = document
                        file_extension = ".mp4"
                    else:
                        raise ValueError(
                            "Unsupported file type. Please upload a photo, GIF, or video."
                        )
                else:
                    raise ValueError("Unsupported media type.")

                # Check file size
                if file_size > MAX_FILE_SIZE:
                    raise ValueError(
                        f"File size exceeds the maximum limit of {MAX_FILE_SIZE // (1024 * 1024)} MB."
                    )

                # Download the media from Telegram
                local_file_path = await self.download_telegram_media(
                    photo, file_extension
                )

                if not local_file_path:
                    raise ValueError("Failed to download media from Telegram")

                existing_image = await self.get_channel_info(chat_id)
                existing_image_url = (
                    existing_image.get("custom_ping_image_url")
                    if existing_image
                    else None
                )

                # Generate a new filename with the current datetime
                current_time = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                if existing_image_url:
                    # Split the existing filename and insert the datetime before the extension
                    parts = existing_image_url.split("/")[-1].rsplit(".", 1)
                    new_filename = f"{parts[0]}_{current_time}{file_extension}"
                else:
                    new_filename = (
                        f"custom_ping_{chat_id}_{current_time}{file_extension}"
                    )

                firebase_url = await upload_to_firebase(local_file_path, new_filename)

                if not firebase_url:
                    raise ValueError("Failed to upload media to Firebase")

                try:
                    os.remove(local_file_path)
                except Exception as e:
                    logger.warning(f"Failed to delete local file: {e}")

                # Update the database with the new Firebase URL
                update_data = {"custom_ping_image_url": firebase_url}

                if event.message:  # Check for caption
                    caption = event.message.message  # Extract the text content
                    update_data["custom_ping_message"] = caption
                    await self.set_custom_ping_message_and_image(
                        user.id, chat_id, caption, firebase_url
                    )
                    self.states[user.id] = State.IDLE
                    if hasattr(self, "temp_data"):
                        self.temp_data.pop("chat_id")
                else:
                    self.channels_collection.update_one(
                        {"chat_id": chat_id}, {"$set": update_data}
                    )
                    self.invalidate_channel_cache(chat_id)
                    await self.client.send_message(
                        user.id,
                        "Media uploaded successfully. Please send your custom ping message now.",
                    )
                    self.states[user.id] = State.AWAITING_CUSTOM_MESSAGE
            except ValueError as e:
                logger.error(f"Error processing media: {e}")
                await self.client.send_message(
                    user.id,
                    f"Error: {str(e)}. Please try again with a smaller file or use /cancel to abort.",
                )
            except Exception as e:
                logger.error(f"Unexpected error processing media: {e}")
                await self.client.send_message(
                    user.id,
                    "An unexpected error occurred while processing the media. Please try again or use /cancel to abort.",
                )
        else:
            await self.client.send_message(
                user.id,
                f"Please send an image, GIF, or video (max {MAX_FILE_SIZE // (1024 * 1024)} MB) for your custom ping. Use /cancel to abort the operation.",
            )

    async def set_custom_ping_message_and_image(
        self, user_id, chat_id, message, firebase_url
    ):
        try:
            update_data = {
                "custom_ping_message": message,
                "custom_ping_image_url": firebase_url,
            }

            self.channels_collection.update_one(
                {"chat_id": chat_id}, {"$set": update_data}
            )
            self.invalidate_channel_cache(chat_id)

            confirmation_message = (
                "Custom ping message and image have been set successfully."
            )
            self.active_message = await self.client.send_message(
                user_id,
                confirmation_message,
                parse_mode="HTML",
                buttons=[Button.inline("Back", "back".encode())],
            )
        except Exception as e:
            logger.error(f"Error setting custom ping message and image: {e}")
            await self.client.send_message(
                user_id,
                "An error occurred while setting the custom ping message and image. Please try again.",
                parse_mode="HTML",
            )

    async def delete_channel(self, user, chat):
        try:
            channel_doc = await self.get_channel_info(chat.id)

            self.channels_collection.update_one(
                {"chat_id": chat.id},
                {
                    "$set": {
                        "is_active": False,
                        "scheduler_start_time": None,
                        "scheduled_inactive_removal": False,
                        "inactivity_duration": None,
                        "notification_interval": None,
                        "notification_start_time": None,
                        "custom_ping_image_url": None,
                        "custom_ping_message": None,
                        "auto_removal_enabled": False,
                    }
                },
            )
            self.invalidate_channel_cache(chat.id)

            if channel_doc and channel_doc.get("custom_ping_image_url"):
                await delete_from_firebase(
                    channel_doc["custom_ping_image_url"].split("/")[-1]
                )

            await self.client.send_message(
                user,
                f"Channel {chat.title} has been deleted successfully. You have to remove and readd the bot to the channel to have access to our services again.",
            )
            await self.handle_about_user(user=user)
        except Exception as e:
            logger.error(f"Error deleting channel: {e}")

    async def check_payment_status(self, user_id: int, chat_id: int) -> bool:
        """
        Check payment status for a channel (supports both OxaPay and Starknet).

        Args:
            user_id: The user ID to check
            chat_id: The chat/channel ID to check

        Returns:
            bool: True if payment is valid or check is skipped, False otherwise
        """
        try:
            now = datetime.now(timezone.utc)

            # Check for active payment (either OxaPay or Starknet)
            payment = self.payment_details_collection.find_one(
                {
                    "admin_id": user_id,
                    "channel_id": chat_id,
                    "status": "active",
                }
            )

            if payment:
                # Check if payment method is specified
                payment_method = payment.get("payment_method", "oxapay")

                if payment_method == "starknet":
                    # Starknet payment - check expiration if applicable
                    next_billing = payment.get("next_billing_date")
                    if next_billing:
                        next_billing = next_billing.replace(tzinfo=timezone.utc)
                        if now > next_billing:
                            return False
                    return True
                else:
                    # OxaPay payment - use existing check
                    payment_status = OxaPayAPI.check_current_plan_status(
                        user_id, chat_id, self.payment_details_collection
                    )
                    return payment_status["active"]

            return False

        except Exception as e:
            logger.error(f"Error checking payment status: {e}")
            return False

    async def check_payment_and_channel_status(
        self, user=None, chat=None, command=None
    ) -> bool:
        """Check if channel has valid payment and status."""
        try:
            # If command is provided, check exclusions first
            if command:
                excluding_commands = {
                    "payment",
                    "about",
                    "back",
                    "aboutBae",
                    "howToCommand",
                    "enterBaeBot",
                    "setGlobalAdSpace",
                    "removeGlobalAdSpace",
                    "manageGlobalAds",
                    "addGlobalAdSpace",
                    "cancelGlobalAdSpace",
                    "removeGlobalAd",
                    "adclick",
                    "viewGlobalMessages",
                    "deleteGlobalMessage",
                    "sendGlobalMessage",
                    "globalMessagesPage",
                    "starknet",  # Starknet payment commands
                }
                if command in excluding_commands:
                    return True

            # Check channel status
            channel = self.channels_collection.find_one({"chat_id": chat.id})
            if not channel or not channel.get("is_active"):
                if user and chat:
                    await self.safe_send_message(
                        user,
                        f"Channel {chat.title} is not active. Please activate the channel first.",
                    )
                return False

            # Check payment status
            if not await self.check_payment_status(user.id if user else None, chat.id):
                if user and chat:
                    logger.info(
                        f"No active payment found for user {user.id}, channel {chat.id}. Sending payment buttons."
                    )
                    await self.send_payment_buttons(chat, user)
                return False

            return True

        except Exception as e:
            logger.error(f"Error checking payment status: {e}")
            return False

    async def notify_admin_payment_pending(self, chat_id: int, admin_id: int):
        """Notify admin about pending payment status."""
        try:
            channel = self.channels_collection.find_one({"chat_id": chat_id})
            if channel.get("payment_notification_sent"):
                return

            message = (
                "⚠️ <b>Payment Status Alert</b>\n\n"
                f"Channel ID: <code>{chat_id}</code>\n"
                "Payment status is pending. Bot services have been paused.\n\n"
                "To resume services:\n"
                "1. Remove the bot from the channel\n"
                "2. Add the bot back\n"
                "3. Complete the payment\n\n"
                "<i>This is a one-time notification.</i>"
            )

            await self.client.send_message(admin_id, message, parse_mode="html")

            self.channels_collection.update_one(
                {"chat_id": chat_id},
                {"$set": {"payment_notification_sent": True, "is_active": False}},
            )

            logger.info(f"Payment pending notification sent for channel {chat_id}")
        except Exception as e:
            logger.error(f"Error sending payment notification: {e}")

    async def handle_starknet_payment_request(
        self, user, channel_id: int, token: str, payment_type: str
    ):
        """Handle Starknet payment request creation."""
        try:
            # Determine amount based on payment type
            amount_usd = {
                "onetime": StarknetPaymentAPI.ONE_TIME_RATE,
                "weekly": StarknetPaymentAPI.WEEKLY_RATE,
                "monthly": StarknetPaymentAPI.MONTHLY_RATE,
                "daily": StarknetPaymentAPI.DAILY_RATE,
            }.get(payment_type, StarknetPaymentAPI.ONE_TIME_RATE)

            # Create payment request
            payment_result = await self.starknet_payment.create_payment_request(
                amount_usd=amount_usd,
                token=token,
                payment_type=payment_type,
                user_id=user.id,
                channel_id=channel_id,
            )

            if not payment_result.get("success"):
                await self.client.send_message(
                    user.id,
                    f"❌ Error creating payment: {payment_result.get('error')}",
                )
                return

            # Store payment request in database
            payment_record = {
                "admin_id": user.id,
                "channel_id": channel_id,
                "payment_method": "starknet",
                "token_type": token,
                "amount_usd": amount_usd,
                "amount_crypto": payment_result["amount_crypto"],
                "payment_address": payment_result["payment_address"],
                "token_contract": payment_result["token_contract"],
                "payment_id": payment_result["payment_id"],
                "payment_type": payment_type,
                "status": "pending",
                "created_at": datetime.now(timezone.utc),
                "expires_at": payment_result["expires_at"],
                "network": payment_result["network"],
            }

            result = self.payment_details_collection.insert_one(payment_record)

            # Get the MongoDB ObjectId (shorter than full payment_id)
            payment_db_id = str(result.inserted_id)

            # Format and send payment instructions
            message = self.starknet_payment.format_payment_message(payment_result)

            verify_button = [
                [
                    Button.inline(
                        "✅ I've Sent Payment",
                        f"strk_vfy_{payment_db_id}",
                    )
                ],
                [Button.inline("⬅️ Back to Payment Options", f"back")],
            ]

            await self.client.send_message(
                user.id,
                message,
                buttons=verify_button,
                parse_mode="markdown",
            )

            log_payment(
                f"Starknet payment request created: {payment_result['payment_id']} - "
                f"{payment_result['amount_crypto']} {token} (${amount_usd})"
            )

        except Exception as e:
            logger.error(f"Error handling Starknet payment request: {e}", exc_info=True)
            await self.client.send_message(
                user.id,
                "❌ An error occurred while creating your payment. Please try again.",
            )

    async def verify_starknet_payment(
        self, user_id: int, chat_id: int, tx_hash: str, payment_id: str
    ) -> bool:
        """
        Verify a Starknet payment transaction.

        Args:
            user_id: User ID
            chat_id: Channel ID
            tx_hash: Transaction hash
            payment_id: Payment ID from database

        Returns:
            bool: True if payment verified successfully
        """
        try:
            # Get payment record
            payment_record = self.payment_details_collection.find_one(
                {
                    "payment_id": payment_id,
                    "admin_id": user_id,
                    "status": "pending",
                }
            )

            if not payment_record:
                logger.warning(f"Payment record not found for {payment_id}")
                return False

            # Check if payment has expired
            expires_at = payment_record["expires_at"].replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > expires_at:
                self.payment_details_collection.update_one(
                    {"payment_id": payment_id}, {"$set": {"status": "expired"}}
                )
                return False

            # Verify transaction on Starknet
            is_valid, error_msg = await self.starknet_payment.verify_transaction(
                tx_hash=tx_hash,
                expected_amount=payment_record["amount_crypto"],
                token=payment_record["token_type"],
            )

            if not is_valid:
                logger.warning(
                    f"Transaction verification failed for {tx_hash}: {error_msg}"
                )
                return False

            # Update payment record
            payment_date = datetime.now(timezone.utc)
            next_billing_date = None

            if payment_record["payment_type"] == "weekly":
                next_billing_date = payment_date + timedelta(days=7)
            elif payment_record["payment_type"] == "monthly":
                next_billing_date = payment_date + timedelta(days=30)
            elif payment_record["payment_type"] == "daily":
                next_billing_date = payment_date + timedelta(days=1)

            self.payment_details_collection.update_one(
                {"payment_id": payment_id},
                {
                    "$set": {
                        "status": "active",
                        "tx_hash": tx_hash,
                        "payment_date": payment_date,
                        "next_billing_date": next_billing_date,
                        "verified_at": datetime.now(timezone.utc),
                    }
                },
            )

            # Update channel status
            self.channels_collection.update_one(
                {"chat_id": chat_id},
                {"$set": {"is_active": True, "payment_method": "starknet"}},
            )

            log_payment(
                f"Starknet payment verified: {payment_id} - "
                f"TX: {tx_hash} - User: {user_id} - Channel: {chat_id}"
            )

            return True

        except Exception as e:
            logger.error(f"Error verifying Starknet payment: {e}", exc_info=True)
            return False

    async def handle_verifypayment_command(self, event):
        """Handle /verifypayment command with transaction hash."""
        try:
            user = await event.get_sender()

            # Parse command: /verifypayment 0x123abc...
            parts = event.text.split(maxsplit=1)

            if len(parts) < 2:
                await self.client.send_message(
                    user.id,
                    "❌ **Invalid Command**\n\n"
                    "**Usage:** `/verifypayment <transaction_hash>`\n\n"
                    "**Example:**\n"
                    "`/verifypayment 0x1234567890abcdef...`\n\n"
                    "Or click the '✅ I've Sent Payment' button to enter your transaction hash.",
                    parse_mode="markdown",
                )
                return

            tx_hash = parts[1].strip()

            # Find the most recent pending Starknet payment for this user
            payment_record = self.payment_details_collection.find_one(
                {
                    "admin_id": user.id,
                    "payment_method": "starknet",
                    "status": "pending",
                },
                sort=[("created_at", -1)],  # Get most recent
            )

            if not payment_record:
                await self.client.send_message(
                    user.id,
                    "❌ **No Pending Payment Found**\n\n"
                    "You don't have any pending Starknet payments.\n\n"
                    "Please start a new payment first.",
                )
                return

            # Check if payment expired
            expires_at = payment_record["expires_at"].replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > expires_at:
                await self.client.send_message(
                    user.id,
                    "❌ **Payment Expired**\n\n"
                    "This payment request has expired.\n"
                    "Please start a new payment.",
                )
                return

            # Show verification in progress
            await self.client.send_message(
                user.id,
                "🔍 **Verifying your transaction on Starknet...**\n\n"
                "This may take a few moments. Please wait...",
            )

            # Verify the payment
            is_verified = await self.verify_starknet_payment(
                user_id=user.id,
                chat_id=payment_record["channel_id"],
                tx_hash=tx_hash,
                payment_id=payment_record["payment_id"],
            )

            if is_verified:
                # Get channel info
                chat = await self.fetch_chat_entity(payment_record["channel_id"])
                explorer_link = self.starknet_payment.get_transaction_explorer_link(
                    tx_hash
                )

                await self.client.send_message(
                    user.id,
                    f"✅ **Payment Verified Successfully!**\n\n"
                    f"🎉 Your payment has been confirmed on Starknet.\n"
                    f"📊 Channel: {chat.title if chat else 'Unknown'}\n"
                    f"💰 Amount: {payment_record['amount_crypto']} {payment_record['token_type']}\n"
                    f"🔗 [View on Starkscan]({explorer_link})\n\n"
                    f"BAE BOT services are now active for your channel!",
                    parse_mode="markdown",
                )
            else:
                await self.client.send_message(
                    user.id,
                    "❌ **Payment Verification Failed**\n\n"
                    "We couldn't verify your transaction. Possible reasons:\n"
                    "• Transaction not found or still pending\n"
                    "• Incorrect transaction hash\n"
                    "• Amount doesn't match\n"
                    "• Transaction failed\n\n"
                    "Please check your transaction and try again:\n"
                    "`/verifypayment <your_tx_hash>`",
                    parse_mode="markdown",
                )

        except Exception as e:
            logger.error(f"Error handling /verifypayment command: {e}", exc_info=True)
            await self.client.send_message(
                user.id,
                "❌ An error occurred while verifying your payment. Please try again.",
            )

    async def handle_starknet_tx_hash_input(self, event, user):
        """Handle transaction hash input for Starknet payment verification."""
        try:
            tx_hash = event.raw_text.strip()

            # Get payment DB ID from temp data
            payment_db_id = self.temp_data.get(f"starknet_payment_{user.id}")

            if not payment_db_id:
                await self.client.send_message(
                    user.id,
                    "❌ Payment session expired. Please start a new payment.",
                )
                self.states[user.id] = State.IDLE
                return

            # Get payment record by MongoDB ObjectId
            payment_record = self.payment_details_collection.find_one(
                {
                    "_id": ObjectId(payment_db_id),
                    "admin_id": user.id,
                }
            )

            if not payment_record:
                await self.client.send_message(
                    user.id,
                    "❌ Payment record not found. Please start a new payment.",
                )
                self.states[user.id] = State.IDLE
                return

            # Show verification in progress
            await self.client.send_message(
                user.id,
                "🔍 **Verifying your transaction on Starknet...**\n\n"
                "This may take a few moments. Please wait...",
            )

            # Verify the payment (pass the payment_id from the record)
            is_verified = await self.verify_starknet_payment(
                user_id=user.id,
                chat_id=payment_record["channel_id"],
                tx_hash=tx_hash,
                payment_id=payment_record["payment_id"],
            )

            if is_verified:
                # Get channel info
                chat = await self.fetch_chat_entity(payment_record["channel_id"])
                explorer_link = self.starknet_payment.get_transaction_explorer_link(
                    tx_hash
                )

                await self.client.send_message(
                    user.id,
                    f"✅ **Payment Verified Successfully!**\n\n"
                    f"🎉 Your payment has been confirmed on Starknet.\n"
                    f"📊 Channel: {chat.title if chat else 'Unknown'}\n"
                    f"💰 Amount: {payment_record['amount_crypto']} {payment_record['token_type']}\n"
                    f"🔗 [View on Starkscan]({explorer_link})\n\n"
                    f"BAE BOT services are now active for your channel!",
                    parse_mode="markdown",
                )

                # Clear temp data
                del self.temp_data[f"starknet_payment_{user.id}"]
            else:
                await self.client.send_message(
                    user.id,
                    "❌ **Payment Verification Failed**\n\n"
                    "We couldn't verify your transaction. Possible reasons:\n"
                    "• Transaction not found or still pending\n"
                    "• Incorrect transaction hash\n"
                    "• Amount doesn't match\n"
                    "• Transaction failed\n\n"
                    "Please check your transaction and try again.\n"
                    "Send /cancel to abort this payment.",
                )

            self.states[user.id] = State.IDLE

        except Exception as e:
            logger.error(f"Error handling Starknet TX hash input: {e}", exc_info=True)
            await self.client.send_message(
                user.id,
                "❌ An error occurred while verifying your payment. Please try again.",
            )
            self.states[user.id] = State.IDLE

    async def verify_active_channels(self):
        """Verify payment status for all active channels."""
        try:
            active_channels = list(self.channels_collection.find({"is_active": True}))
            for channel in active_channels:
                chat_id = channel["chat_id"]
                admin_id = channel.get("admin_id")
                chat = await self.fetch_chat_entity(chat_id)

                if not await self.check_payment_and_channel_status(
                    user=None, chat=chat, command=None
                ):
                    if admin_id:
                        await self.notify_admin_payment_pending(chat_id, admin_id)
                        await self.channels_collection.update_one(
                            {"chat_id": chat_id},
                            {"$set": {"is_active": False}},
                        )
                    logger.warning(
                        f"Channel {chat_id} deactivated due to payment status"
                    )

        except Exception as e:
            logger.error(f"Error verifying active channels: {e}")

    async def fetch_chat_entity(
        self, identifier: int, max_retries: int = 3
    ) -> Optional[types.User]:
        """Fetch chat entity with retry logic for Telegram server issues."""
        for attempt in range(max_retries):
            try:
                entity = await self.client.get_entity(identifier)
                if entity:
                    return entity
            except RpcMcgetFailError:
                if attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 2
                    logger.warning(
                        f"Telegram server issue, retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})"
                    )
                    await asyncio.sleep(wait_time)
                    continue
                logger.error(f"Failed to get entity after {max_retries} retries")
            except Exception as e:
                logger.warning(f"Initial fetch attempt failed for ID {identifier}: {e}")

            peer_types = [
                PeerChat,
                PeerUser,
                PeerChannel,
                InputPeerChat,
                InputPeerUser,
                InputPeerChannel,
            ]

            for peer_type in peer_types:
                try:
                    entity = await self.client.get_entity(peer_type(identifier))
                    if entity:
                        return entity
                except RpcMcgetFailError:
                    if attempt < max_retries - 1:
                        wait_time = (attempt + 1) * 2
                        logger.warning(
                            f"Telegram server issue with {peer_type.__name__}, "
                            f"retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})"
                        )
                        await asyncio.sleep(wait_time)
                        break
                    continue
                except Exception:
                    continue

        logger.error(f"Failed to fetch entity for ID {identifier} after all attempts")
        return None

    async def handle_callback(self, event):
        try:
            data = event.data.decode("utf-8")
            split_data = data.split("_")
            user = await event.get_sender()

            if split_data[0] == "adclick":
                if split_data[1] == "global":
                    try:
                        ad_space = self.global_adspaces_collection.find_one(
                            {"_id": ObjectId(split_data[2])}
                        )
                    except Exception as e:
                        return logger.warning(
                            f"Invalid ObjectId format: {split_data[2]}"
                        )
                else:
                    ad_space = self.ad_spaces_collection.find_one(
                        {"ad_label": split_data[2], "chat_id": int(split_data[1])}
                    )

                if ad_space:
                    if split_data[1] == "global":
                        await self.track_ad_click(
                            ad_space["_id"], user.id, split_data[3], True
                        )
                    else:
                        await self.track_ad_click(
                            ad_space["_id"], user.id, split_data[1], False
                        )

                    ad_url = ad_space.get("ad_url")
                    if ad_url:
                        await event.answer("Opening link...")
                        await event.respond(
                            f"Here's your link: {ad_url}", link_preview=True
                        )
                        return
                else:
                    return logger.warning(f"Ad space not found: {split_data[2]}")

            if split_data[0] not in ["notify", "schedule"]:
                await event.answer("Processing...")

            if split_data[0] == "enterBaeBot":
                user_record = self.temp_data.get(user.id)
                if user_record:
                    return await self.handle_user_channels(user, user_record)
                else:
                    self.active_message = None
                    return await self.client.send_message(
                        user.id, "An error occurred. Please try /start again."
                    )
            if split_data[0] == "chatWithBae":
                return await self.client.send_message(
                    user.id,
                    "Hello! How can I assist you today? If you have any questions or topics you'd like to discuss, feel free to share, and I'll do my best to provide you with helpful and informative responses.",
                )

            # Starknet payment handlers
            if split_data[0] == "starknet" and split_data[1] == "payment":
                if split_data[2] == "select":
                    # Show token selection
                    channel_id = int(split_data[3])
                    buttons = [
                        [
                            Button.inline(
                                "💎 Pay with STRK",
                                f"starknet_token_STRK_onetime_{channel_id}",
                            )
                        ],
                        [
                            Button.inline(
                                "🔷 Pay with ETH",
                                f"starknet_token_ETH_onetime_{channel_id}",
                            )
                        ],
                        [
                            Button.inline(
                                "₿ Pay with WBTC",
                                f"starknet_token_WBTC_onetime_{channel_id}",
                            )
                        ],
                        [Button.inline("⬅️ Back", f"back")],
                    ]
                    await self.client.send_message(
                        user.id,
                        "🌟 **Select Your Token**\n\nChoose which token you'd like to use for payment on Starknet:",
                        buttons=buttons,
                    )
                    return

            if split_data[0] == "starknet" and split_data[1] == "token":
                token = split_data[2]
                payment_type = split_data[3]
                channel_id = int(split_data[4])

                # Create Starknet payment request
                await self.handle_starknet_payment_request(
                    user, channel_id, token, payment_type
                )
                return

            if split_data[0] == "strk" and split_data[1] == "vfy":
                # User clicked "I've Sent Payment" button
                # split_data[2] is the MongoDB ObjectId
                payment_db_id = split_data[2]

                # Store payment DB ID in temp data
                self.temp_data[f"starknet_payment_{user.id}"] = payment_db_id

                # Set state to await tx hash
                self.states[user.id] = State.AWAITING_STARKNET_TX_HASH

                await self.client.send_message(
                    user.id,
                    "📝 **Enter Transaction Hash**\n\n"
                    "Please send your Starknet transaction hash to verify your payment.\n\n"
                    "You can find this in your wallet after sending the transaction.\n"
                    "It should start with `0x`...\n\n"
                    "Send /cancel to abort this payment.",
                )
                return

            if split_data[0] == "back":
                user_record = self.temp_data.get(user.id)
                if user_record:
                    return await self.handle_user_channels(user, user_record)
                else:
                    user_record = await self.get_user_info(user.id)

                    if user_record:
                        return await self.handle_user_channels(user, user_record)
                    else:
                        self.active_message = None
                        error_message = "An error occurred. Please try /start again."
                        return await self.client.send_message(user.id, error_message)

            chat = None
            for item in split_data:
                if item.isdigit():
                    chat = await self.fetch_chat_entity(int(item))
                    if chat:
                        break

            if not chat:
                await self.client.send_message(
                    user.id,
                    "Unable to get entity for the provided data. Try removing and adding the bot again in the channel.",
                )
                raise ValueError("Unable to get entity for the provided data")

            if not await self.check_payment_and_channel_status(
                user, chat, split_data[0]
            ):
                return

            if split_data[0] == "remove":
                category = split_data[1]
                channel_id = split_data[3] if category == "user" else split_data[2]
                chat = await self.fetch_chat_entity(int(channel_id))

                if category == "all":
                    count_tasks = [
                        self.count_and_list_category_users(chat, cat)
                        for cat in CATEGORIES
                    ]
                    results = await asyncio.gather(*count_tasks)
                    total_count = sum(results)

                    if total_count > 0:
                        buttons = [
                            [
                                Button.inline(
                                    "Yes, remove all",
                                    f"confirmRemove_all_{chat.id}".encode(),
                                )
                            ],
                            [
                                Button.inline(
                                    "No, cancel", f"cancelRemove_all_{chat.id}".encode()
                                )
                            ],
                        ]
                        await self.client.send_message(
                            user,
                            f"There are {total_count} users to remove across all specified categories. Are you sure you want to remove them?",
                            buttons=buttons,
                        )
                    else:
                        await self.client.send_message(
                            user,
                            "There are no users to remove across all specified categories.",
                        )
                elif category == "user":
                    to_remove_user_id = int(split_data[2])
                    chat_id = int(split_data[3])
                    chat = await self.fetch_chat_entity(chat_id)
                    admins = await self.get_admin_bot_ids(chat)

                    if to_remove_user_id in admins:
                        await self.client.send_message(
                            user, "Admins or the creator cannot be kicked."
                        )
                    else:
                        try:
                            participant = await self.client(
                                GetParticipantsRequest(
                                    chat,
                                    filter=ChannelParticipantsAdmins(),
                                    offset=0,
                                    limit=1,
                                    hash=0,
                                )
                            )
                            if any(
                                p.user_id == to_remove_user_id
                                for p in participant.users
                                if isinstance(
                                    p,
                                    (
                                        ChannelParticipantAdmin,
                                        ChannelParticipantCreator,
                                    ),
                                )
                            ):
                                await self.client.send_message(
                                    user,
                                    "This user has administrative privileges and cannot be kicked.",
                                )
                            else:
                                try:
                                    await self.client.kick_participant(
                                        chat, to_remove_user_id
                                    )
                                    kicked_user = await self.fetch_chat_entity(
                                        to_remove_user_id
                                    )
                                    await self.client.send_message(
                                        user,
                                        f"<b>{kicked_user.username or kicked_user.first_name}</b> has been successfully kicked.",
                                        parse_mode="html",
                                    )
                                except ChatAdminRequiredError:
                                    await self.client.send_message(
                                        user,
                                        "Failed to kick the user - bot lacks the necessary admin rights.",
                                    )
                        except Exception as e:
                            await self.client.send_message(
                                user, f"An error occurred: {str(e)}"
                            )
                else:
                    count, users = await self.count_and_list_category_users(
                        chat, category
                    )
                    if count > 0:
                        batch_size = 100
                        user_batches = [
                            users[i : i + batch_size]
                            for i in range(0, len(users), batch_size)
                        ]

                        for idx, user_batch in enumerate(user_batches):
                            user_list = "\n".join(
                                [
                                    (
                                        f"@{u.username}"
                                        if u.username
                                        else f"{u.first_name or 'Deleted Account'} {u.last_name or ''}".strip()
                                    )
                                    for u in user_batch
                                ]
                            )

                            message = (
                                f"The following are the {count} {category} users "
                                f"in {chat.title}:\n\n{user_list}"
                            )

                            if idx == len(user_batches) - 1:
                                message += "\n\nAre you sure you want to remove them?"
                                buttons = [
                                    [
                                        Button.inline(
                                            "Yes, remove them",
                                            f"confirmRemove_{category}_{chat.id}".encode(),
                                        )
                                    ],
                                    [
                                        Button.inline(
                                            "No, cancel",
                                            f"cancelRemove_{category}_{chat.id}".encode(),
                                        )
                                    ],
                                ]
                                await self.client.send_message(
                                    user, message, buttons=buttons
                                )
                            else:
                                await self.client.send_message(user, message)
                    else:
                        await self.client.send_message(
                            user, f"There are no {category} users in {chat.title}."
                        )
            elif split_data[0] == "delete":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                if self.active_message:
                    await self.active_message.edit(
                        f"Are you sure you want to delete {chat.title}?",
                        buttons=[
                            [
                                Button.inline(
                                    "Yes", f"confirmDelete_{channel_id}".encode()
                                )
                            ],
                            [
                                Button.inline(
                                    "No", f"cancelDelete_{channel_id}".encode()
                                )
                            ],
                        ],
                    )
                else:
                    self.active_message = await self.client.send_message(
                        user,
                        f"Are you sure you want to delete {chat.title}?",
                        buttons=[
                            [
                                Button.inline(
                                    "Yes", f"confirmDelete_{channel_id}".encode()
                                )
                            ],
                            [
                                Button.inline(
                                    "No", f"cancelDelete_{channel_id}".encode()
                                )
                            ],
                        ],
                    )
            elif split_data[0] == "confirmDelete":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                await self.delete_channel(user, chat)
                await self.delete_message_safely(user, self.active_message.id)
                self.active_message = None
            elif split_data[0] == "cancelDelete":
                await event.answer("Deletion Cancelled", alert=True)
                await self.delete_message_safely(user, self.active_message.id)
                self.active_message = None
            elif split_data[0] == "schedule":
                channel_id = int(split_data[1])
                duration_str = split_data[2]
                enable = split_data[3] == "true"
                chat = await self.fetch_chat_entity(channel_id)

                duration_hours = int(duration_str.replace("hours", ""))
                inactivity_duration = duration_hours * 3600

                start_time = datetime.now(timezone.utc) + timedelta(
                    seconds=inactivity_duration
                )

                if enable:
                    self.channels_collection.update_one(
                        {"chat_id": chat.id},
                        {
                            "$set": {
                                "scheduler_start_time": start_time,
                                "scheduled_inactive_removal": True,
                                "inactivity_duration": inactivity_duration,
                            }
                        },
                    )
                    self.invalidate_channel_cache(chat.id)

                    buttons = [
                        [
                            Button.inline(
                                f"Notify every {interval}",
                                f"notify_{chat.id}_{interval}".encode(),
                            )
                        ]
                        for interval in [
                            # "15min",
                            # "30min",
                            "1hour",
                            "2hours",
                            "4hours",
                            "12hours",
                            "24hours",
                        ]
                    ]
                    buttons.append([Button.inline("Back", "back".encode())])

                    if duration_hours < 24:
                        duration_message = f"<b>{duration_hours} hours</b>"
                    else:
                        days = duration_hours // 24
                        remaining_hours = duration_hours % 24
                        if remaining_hours == 0:
                            duration_message = (
                                f"<b>{days} {'day' if days == 1 else 'days'}</b>"
                            )
                        else:
                            duration_message = f"<b>{days} {'day' if days == 1 else 'days'} and {remaining_hours} {'hour' if remaining_hours == 1 else 'hours'}</b>"

                    await self.client.send_message(
                        user,
                        f"Scheduled inactive user removal every {duration_message} for {chat.title}.\n"
                        f"Next removal time: {start_time.strftime('%Y-%m-%d %H:%M:%S UTC')}",
                        parse_mode="HTML",
                    )
                    if self.active_message is not None:
                        await self.active_message.edit(
                            "<b>Choose the notification interval:</b>",
                            buttons=buttons,
                            parse_mode="HTML",
                        )
                    else:
                        self.active_message = await self.client.send_message(
                            user,
                            "<b>Choose the notification interval:</b>",
                            buttons=buttons,
                            parse_mode="HTML",
                        )
                else:
                    self.channels_collection.update_one(
                        {"chat_id": chat.id},
                        {
                            "$set": {
                                "scheduler_start_time": None,
                                "scheduled_inactive_removal": False,
                                "inactivity_duration": None,
                                "notification_interval": None,
                                "notification_start_time": None,
                                "last_pre_notification_time": None,
                                "last_notification_time": None,
                            }
                        },
                    )
                    self.invalidate_channel_cache(chat.id)
                    await self.delete_message_safely(user, self.active_message.id)
                    self.active_message = None
                    await event.answer(
                        f"Disabled inactive user removal for {chat.title}.",
                        alert=True,
                    )
                    await self.handle_about_user(user)
            elif split_data[0] == "notify":
                channel_id = int(split_data[1])
                interval = split_data[2]
                chat = await self.fetch_chat_entity(channel_id)
                start_time = datetime.now(timezone.utc)

                interval_seconds = {
                    "15min": MINUTES_15,
                    "30min": MINUTES_30,
                    "1hour": HOURS_1,
                    "2hours": HOURS_2,
                    "4hours": HOURS_4,
                    "12hours": HOURS_12,
                    "24hours": HOURS_24,
                }.get(interval, HOURS_1)

                self.channels_collection.update_one(
                    {"chat_id": chat.id},
                    {
                        "$set": {
                            "notification_start_time": start_time,
                            "notification_interval": interval_seconds,
                        }
                    },
                )
                self.invalidate_channel_cache(chat.id)

                await event.answer(
                    f"Scheduled notifications every {interval} for {chat.title}.",
                    alert=True,
                )
                await self.delete_message_safely(user, self.active_message.id)
                self.active_message = None
                await self.handle_about_user(user)
            elif split_data[0] == "confirmRemove":
                _, category, channel_id = split_data
                chat = await self.fetch_chat_entity(int(channel_id))
                try:
                    if category == "all":
                        await self.remove_users(chat, user.id, CATEGORIES)
                    else:
                        await self.remove_users(chat, user.id, category)
                except Exception as e:
                    await self.notify_admin_of_error(
                        user.id,
                        f"Error removing users from {chat.title}: {e}",
                    )

                # Add back button after confirmation
                self.active_message = await self.client.send_message(
                    user.id,
                    f"Users have been removed from {chat.title}.",
                    buttons=[Button.inline("Back", "back".encode())],
                )
            elif split_data[0] == "cancelRemove":
                _, category, channel_id = split_data
                await self.client.send_message(
                    user.id, f"Removal of {category} users canceled."
                )
            elif split_data[0] == "payment":
                payment_type = split_data[1]
                channel_id = int(split_data[2])
                user_info = await self.get_user_info(user.id)
                if not user_info:
                    await self.client.send_message(
                        user.id,
                        "User not found",
                    )
                    return

                if payment_type == "weekly":
                    amount = OxaPayAPI.WEEKLY_RATE
                elif payment_type == "monthly":
                    amount = OxaPayAPI.MONTHLY_RATE
                elif payment_type == "daily":
                    amount = OxaPayAPI.DAILY_RATE
                elif payment_type == "onetime":
                    amount = OxaPayAPI.ONE_TIME_RATE
                else:
                    return await self.client.send_message(
                        user.id, "Invalid duration selection"
                    )
                current_time = datetime.now(timezone.utc)
                existing_payment = self.payment_details_collection.find_one(
                    {
                        "admin_id": user.id,
                        "channel_id": channel_id,
                        "status": "waiting",
                        "payment_type": payment_type,
                    }
                )

                if existing_payment:
                    created_at = existing_payment["created_at"].replace(
                        tzinfo=timezone.utc
                    )
                    time_diff = current_time - created_at

                    if time_diff < timedelta(minutes=60):
                        if time_diff < timedelta(minutes=10):
                            await self.client.send_message(
                                user,
                                "Please complete your payment - Return once blockchain confirms - Type /start to Activate BAEBOT",
                                buttons=[
                                    Button.url("Pay", existing_payment["pay_link"])
                                ],
                            )
                            return
                    self.payment_details_collection.delete_one(
                        {"_id": existing_payment["_id"]}
                    )

                description = f"{payment_type.capitalize()} payment for channel access"
                order_id = OxaPayAPI.generate_order_id("new", user.id, channel_id)

                payment_response = OxaPayAPI.create_invoice(
                    amount, order_id=order_id, description=description
                )
                result = OxaPayAPI.handle_response(payment_response)
                if result["success"]:
                    self.payment_details_collection.insert_one(
                        {
                            "admin_id": user.id,
                            "channel_id": channel_id,
                            "track_id": result["track_id"],
                            "payment_type": payment_type,
                            "amount": amount,
                            "created_at": current_time,
                            "pay_link": result["pay_link"],
                            "status": OxaPayAPI.PAYMENT_WAITING_STATUS,
                        }
                    )
                    await self.client.send_message(
                        user,
                        "Please complete your payment - Return once blockchain confirms - Type /start to Activate BAEBOT",
                        buttons=[Button.url("Pay", result["pay_link"])],
                    )
                else:
                    await self.client.send_message(
                        user.id,
                        f"Invoice creation failed: {result['error']} - {result['message']}",
                    )
            elif split_data[0] == "channel":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                await self.show_actions(event, chat.id)
            elif split_data[0] == "cancel":
                if split_data[1] == "search":
                    await self.client.send_message(user.id, "Search cancelled.")
            elif split_data[0] == "search":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                self.selected_chat_id = chat.id
                await self.request_search_phrase(user=user, chat=chat)
            elif split_data[0] in ["next", "prev"]:
                page = int(split_data[1])
                chat = await self.fetch_chat_entity(self.selected_chat_id)
                await self.show_search_results(user, chat, page)
            elif split_data[0] == "about":
                user_id = int(split_data[1])
                if user_id == user.id:
                    await self.handle_about_user(user)
                else:
                    await self.client.send_message(user, "Invalid request.")
            elif split_data[0] == "ping":
                if split_data[1] == "custom":
                    channel_id = int(split_data[2])
                    chat = await self.fetch_chat_entity(channel_id)
                    buttons = [
                        [
                            Button.inline(
                                "Use Default Message",
                                f"ping_default_{channel_id}".encode(),
                            )
                        ],
                    ]
                    await self.client.send_message(
                        user,
                        "Please send an image with a caption for your custom ping message. "
                        f"NOTE: Ping Image should be PNG, JPEG, GIF, or video (max {MAX_FILE_SIZE // (1024 * 1024)} MB) format for your custom ping. "
                        "Use /cancel to abort the operation. ",
                        buttons=buttons,
                    )
                    self.states[user.id] = State.AWAITING_CUSTOM_PING
                    self.temp_data = {"chat_id": channel_id}
                elif split_data[1] == "default":
                    channel_id = int(split_data[2])
                    await self.set_custom_ping_message_and_image(
                        user.id, channel_id, None, None
                    )
                    self.states[user.id] = State.IDLE
                    if hasattr(self, "temp_data"):
                        self.temp_data.pop("chat_id")
            elif split_data[0] == "aboutBae":
                caption = (
                    "<b>🌟 Introducing BAE BOT 🌟</b>\n"
                    "Your go-to Telegram bot for maintaining an engaged and dynamic community! 🤖\n\n"
                    "<b>✨ Features:</b>\n"
                    "🔍 Actively scans and monitors user activity.\n"
                    "👥 Ensures only the most active and engaged members remain.\n"
                    "🚀 Say goodbye to manual clean-ups and hello to a vibrant group experience!\n"
                    "📢 Create and customize your own ad spaces on your servers!\n\n"
                    "<b>Stay Up to Date with BAE_BOT!</b>\n\n"
                    "<b>Links:</b>\n"
                    "🔗 <a href='https://x.com/BaeBoT_Tech'>X</a>\n"
                    "🤖 <a href='https://t.me/BaeBoT_TechBot'>BAEBOT</a>\n"
                    "📢 <a href='https://t.me/BAEBOT_TECH_INFO'>BOT INFO/UPDATES</a>\n"
                    "🌐 <a href='https://www.baebot.tech'>Web</a>\n"
                    "📧 <a href='mailto:baebotinfo@gmail.com'>Email</a>"
                )
                profile_photo = await self.get_bot_profile_photo()
                if profile_photo:
                    await self.client.send_file(
                        chat,
                        profile_photo,
                        caption=caption,
                        parse_mode="HTML",
                        buttons=[[Button.inline("Back", "back".encode())]],
                    )
                else:
                    try:
                        await self.client.send_file(
                            chat,
                            "Bae.jpeg",
                            caption=caption,
                            parse_mode="HTML",
                            buttons=[[Button.inline("Back", "back".encode())]],
                        )
                    except Exception as e:
                        await self.client.send_message(
                            chat,
                            caption=caption,
                            parse_mode="HTML",
                            buttons=[[Button.inline("Back", "back".encode())]],
                        )
            elif split_data[0] == "howToCommand":
                caption = (
                    "<b>🌟 Bae Bot Guide 🌟</b>\n\n"
                    "<b>🚀 Getting Started:</b>\n"
                    "1️⃣ Find <a href='https://t.me/BAEBOT_TECHBOT'>@BAEBOT_TECHBOT</a> on Telegram\n"
                    "2️⃣ Invite Bae Bot to your server\n"
                    "3️⃣ Promote <b>BAE_BOT</b> to Admin (all permissions)\n"
                    "4️⃣ Type /start in server chat\n"
                    "5️⃣ Follow BAE_BOT's prompts\n"
                    "6️⃣ Complete payment:\n"
                    "   💰 Choose currency\n"
                    "   ⏳ Pay and await confirmation\n"
                    "7️⃣ Return to BAE_BOT\n"
                    "8️⃣ Your server is now active! 🎉\n\n"
                    "<b>✨ Main Features:</b>\n"
                    "🔹 <b>AI-Powered Spam Protection:</b>\n"
                    "   🧠 Advanced AI spam detection with GPT-4o\n"
                    "   🌐 Web search integration for context\n"
                    "   🎯 Real-time message analysis\n"
                    "   🔍 Pattern recognition for spam messages\n"
                    "   ⚡ Instant spam moderation\n"
                    "   🎚️ Adjustable sensitivity levels (low/medium/high)\n"
                    "   📊 Violation tracking system\n"
                    "   🛡️ Customizable actions (warn/mute/kick/ban)\n"
                    "   🚫 Temporary chat restrictions\n\n"
                    "🔹 <b>Server Management:</b>\n"
                    "   📊 View Bae Bot-managed servers\n"
                    "   ⏱️ Monitor with timers and pings\n"
                    "   💾 Redis-powered caching system\n"
                    "   ⚡ High-performance processing\n\n"
                    "🔹 <b>Inactive User Removal:</b>\n"
                    "   🔄 Auto-scan every 5 minutes\n"
                    "   ⚡ Toggle auto-removal on/off\n\n"
                    "🔹 <b>Custom Notifications:</b>\n"
                    "   ⏰ Set 1-24 hour intervals\n"
                    "   🎨 Personalize with media\n"
                    "   💬 Custom ping messages\n\n"
                    "🔹 <b>User Management:</b>\n"
                    "   👥 Track and remove inactive users\n"
                    "   🏆 View top active users\n"
                    "   🧹 Clear deleted accounts\n"
                    "   🔍 Search users with filters\n\n"
                    "🔹 <b>Channel Controls:</b>\n"
                    "   ⏸️ Deactivate as needed\n"
                    "   ▶️ Reactivate paid servers\n\n"
                    "🔹 <b>Customize Adspace:</b>\n"
                    "   📢 Create your own custom ads with info and links\n"
                    "   🤝 Sell the Adspace to collaborate with other projects\n"
                    "   🔄 Enable or disable ad spaces as needed\n"
                    "   🕒 Run ads 24/7 to maximize visibility\n\n"
                    "🔹 <b>Ad Space:</b>\n"
                    "   📢 Create custom ads with info and links\n"
                    "   🤝 Collaborate with other projects\n"
                    "   🔄 Enable or disable ad spaces\n"
                    "   📊 Track ad performance\n\n"
                    "🔹 <b>Performance Features:</b>\n"
                    "   ⚡ Redis-powered message queue\n"
                    "   🚀 Efficient caching system\n"
                    "   🔄 Optimized batch processing\n"
                    "   ⏱️ Fast response times\n\n"
                    "🔹 <b>Support:</b>\n"
                    "   📧 Email: baebotinfo@gmail.com\n\n"
                    "🌐 Learn more at https://www.baebot.tech"
                )
                self.active_message = await self.client.send_message(
                    chat,
                    caption,
                    parse_mode="HTML",
                    buttons=[[Button.inline("Back", "back".encode())]],
                )
            elif split_data[0] == "checkInactive":
                try:
                    channel_id = int(split_data[1])
                    admin_user = user  # Assuming 'user' is the admin interacting

                    chat = await self.fetch_chat_entity(channel_id)
                    if not chat:
                        # Handle case where chat entity couldn't be fetched
                        error_msg = f"Could not find channel with ID {channel_id}."
                        logger.warning(error_msg)
                        # Try to inform the user
                        try:
                            if self.active_message:
                                await self.active_message.edit(error_msg, buttons=[])
                            else:
                                await self.client.send_message(user.id, error_msg)
                        except Exception as report_err:
                            logger.error(
                                "Failed to notify user about missing channel: %s",
                                report_err,
                            )
                        finally:
                            self.active_message = None  # Clear message state
                        return  # Use early return

                    inactive_count, _ = await self.count_inactive_users(chat)

                    message: str
                    if inactive_count == 0:
                        message = f"✅ No inactive users found in {chat.title}."
                    else:
                        message = f"<b>Total Inactive Users: {inactive_count}</b>"

                    buttons = []

                    # Add "Remove Inactive Users" button if there are any
                    if inactive_count > 0:
                        try:
                            remove_btn_data = f"removeInactive_{channel_id}".encode()
                            buttons.append(
                                [
                                    Button.inline(
                                        f"🗑️ Remove {inactive_count} Inactive Users",
                                        remove_btn_data,
                                    )
                                ]
                            )
                        except Exception as e:
                            logger.error(
                                "Error creating Remove Inactive button: %s",
                                e,
                                exc_info=True,
                            )

                    # Add "Back" button to return to the channel management view
                    try:
                        back_data = f"channel_{channel_id}".encode()
                        buttons.append([Button.inline("🔙 Back to Channel", back_data)])
                    except Exception as e:
                        logger.error("Error creating Back button: %s", e, exc_info=True)

                    # Send or edit the message using HTML parse mode
                    parse_mode = "HTML"
                    try:
                        if self.active_message:
                            # Attempt to edit the existing message
                            edited_message = await self.active_message.edit(
                                text=message,
                                buttons=buttons,
                                parse_mode=parse_mode,
                            )
                            self.active_message = edited_message
                        else:
                            self.active_message = await self.client.send_message(
                                admin_user.id,
                                message,
                                buttons=buttons,
                                parse_mode=parse_mode,
                            )
                    except MessageNotModifiedError:
                        logger.info("Message content unchanged, skipping edit.")
                    except (
                        MessageIdInvalidError,
                        MessageAuthorRequiredError,
                        ChannelPrivateError,
                    ) as edit_error:
                        logger.warning(
                            "Failed to edit message (%s), sending new one. Error: %s",
                            type(edit_error).__name__,
                            edit_error,
                        )
                        self.active_message = None  # Clear invalid reference
                        try:
                            # Send a new message as fallback
                            self.active_message = await self.client.send_message(
                                chat_id=admin_user.id,
                                message=message,
                                buttons=buttons,
                                parse_mode=parse_mode,
                            )
                        except Exception as send_error:
                            logger.error(
                                "Fallback send message also failed: %s",
                                send_error,
                                exc_info=True,
                            )
                            self.active_message = None  # Ensure it's None if send fails
                    except Exception as e:
                        # Catch other potential errors during send/edit
                        logger.error(
                            "Failed to send or edit message: %s", e, exc_info=True
                        )
                        # Try to inform the user about the failure via a new message
                        try:
                            await self.client.send_message(
                                admin_user.id,
                                "⚠️ Error displaying inactive users count.",
                            )
                        except Exception as report_err:
                            logger.error(
                                "Failed to send error notification: %s", report_err
                            )
                        self.active_message = None  # Clear potentially invalid ref
                except ValueError as e:
                    # Handle potential errors from int() conversion
                    logger.error("Invalid data format in callback query: %s", e)
                    error_message = "❌ Invalid request format."
                    try:
                        if self.active_message:
                            await self.active_message.edit(
                                text=error_message, buttons=[]
                            )
                        else:
                            await self.client.send_message(user.id, error_message)
                    except Exception as report_err:
                        logger.error("Failed to report format error: %s", report_err)
                    finally:
                        self.active_message = None
                except Exception as e:
                    # Catch errors in the main logic (fetching data, etc.)
                    logger.error("Error in checkInactive handler: %s", e, exc_info=True)
                    error_message = f"❌ An unexpected error occurred: {str(e)}"
                    try:
                        # Try to edit the active message to show the error
                        if self.active_message:
                            await self.active_message.edit(
                                text=error_message, buttons=[]  # Clear buttons on error
                            )
                        else:
                            # Otherwise, send a new message
                            await self.client.send_message(user.id, error_message)
                    except Exception as report_error:
                        logger.error(
                            "Failed to report handler error to user: %s",
                            report_error,
                            exc_info=True,
                        )
                    finally:
                        # Ensure active_message is cleared after a handler error
                        self.active_message = None
            elif split_data[0] == "removeInactive":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)

                # Confirm with the user
                confirm_message = "Are you sure you want to remove inactive users now?"
                confirm_buttons = [
                    [
                        Button.inline(
                            "Yes, remove now",
                            f"confirmRemoveInactive_{channel_id}".encode(),
                        )
                    ],
                    [
                        Button.inline(
                            "No, cancel", f"cancelRemoveInactive_{channel_id}".encode()
                        )
                    ],
                ]
                if self.active_message is not None:
                    await self.active_message.edit(
                        text=confirm_message, buttons=confirm_buttons
                    )
                    self.active_message = None
                else:
                    self.active_message = await self.client.send_message(
                        user.id, confirm_message, buttons=confirm_buttons
                    )
            elif split_data[0] == "removeInactiveNow":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)

                # Confirm with the user
                confirm_message = "Are you sure you want to remove inactive users now?"
                confirm_buttons = [
                    [
                        Button.inline(
                            "Yes, remove now",
                            f"confirmRemoveInactive_{channel_id}".encode(),
                        )
                    ],
                    [
                        Button.inline(
                            "No, cancel", f"cancelRemoveInactive_{channel_id}".encode()
                        )
                    ],
                ]
                if self.active_message is not None:
                    await self.active_message.edit(
                        text=confirm_message, buttons=confirm_buttons
                    )
                    self.active_message = None
                else:
                    self.active_message = await self.client.send_message(
                        user.id, confirm_message, buttons=confirm_buttons
                    )
            elif split_data[0] == "confirmRemoveInactive":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)

                # Perform the removal
                try:
                    removed_count = await self.remove_users(chat, user.id, "inactive")
                except Exception as e:
                    await self.notify_admin_of_error(
                        user.id,
                        f"Error removing inactive users from {chat.title}: {e}",
                    )
                    return

                # Get the channel info
                channel_info = await self.get_channel_info(channel_id)
                inactivity_duration = channel_info.get("inactivity_duration")
                scheduler_active = channel_info.get("scheduled_inactive_removal", False)

                # Reset the timer only if the scheduler is active
                if scheduler_active and inactivity_duration is not None:
                    new_start_time = datetime.now(timezone.utc) + timedelta(
                        seconds=inactivity_duration
                    )
                    self.channels_collection.update_one(
                        {"chat_id": channel_id},
                        {"$set": {"scheduler_start_time": new_start_time}},
                    )
                    self.invalidate_channel_cache(channel_id)
                    timer_reset_message = "The removal timer has been reset."
                elif scheduler_active:
                    timer_reset_message = "The removal timer could not be reset as the inactivity duration is not set."
                else:
                    timer_reset_message = (
                        "The scheduler is not active, so the timer was not reset."
                    )

                # Inform the user
                message = (
                    f"Removed {removed_count} inactive users. {timer_reset_message}"
                )
                if self.active_message is not None:
                    await self.active_message.edit(
                        text=message,
                        buttons=[
                            Button.inline("Back", f"channel_{channel_id}".encode())
                        ],
                    )
                    self.active_message = None
                else:
                    self.active_message = await self.client.send_message(
                        user.id,
                        message,
                        buttons=[
                            Button.inline("Back", f"channel_{channel_id}".encode())
                        ],
                    )
            elif split_data[0] == "cancelRemoveInactive":
                channel_id = int(split_data[1])
                if self.active_message is not None:
                    await self.active_message.edit(
                        text="Inactive user removal cancelled.",
                        buttons=[
                            Button.inline("Back", f"channel_{channel_id}".encode())
                        ],
                    )
                    self.active_message = None
                else:
                    self.active_message = await self.client.send_message(
                        user.id,
                        "Inactive user removal cancelled.",
                        buttons=[
                            Button.inline("Back", f"channel_{channel_id}".encode())
                        ],
                    )
            elif split_data[0] == "rentAd":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                await self.rent_ad_space(user, chat)
            elif split_data[0] == "removeRentedAd":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                await self.remove_ad_space(user, chat)
            elif split_data[0] == "cancelAdRental":
                channel_id = int(split_data[1])
                self.states[user.id] = State.IDLE
                self.temp_data.pop(user.id, None)
                await self.show_actions(event, chat_id)
            elif split_data[0] == "cancelGlobalAdRental":
                self.states[user.id] = State.IDLE
                self.temp_data.pop(user.id, None)
                await self.show_actions(event, chat_id)
            elif split_data[0] == "setGlobalAdSpace":
                await self.rent_global_ad_space(user)
            elif split_data[0] == "removeGlobalAdSpace":
                await self.remove_global_ad_space(user)
            elif split_data[0] == "toggleAutoRemoval":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                channel_info = await self.get_channel_info(channel_id)
                current_state = channel_info.get("auto_removal_enabled", True)

                # Toggle the state
                self.channels_collection.update_one(
                    {"chat_id": channel_id},
                    {"$set": {"auto_removal_enabled": not current_state}},
                )
                self.invalidate_channel_cache(channel_id)

                new_state = "disabled" if current_state else "enabled"
                if self.active_message is not None:
                    await self.active_message.edit(
                        text=f"Auto-removal has been {new_state} for {chat.title}.",
                        buttons=[
                            Button.inline("Back", f"channel_{channel_id}".encode())
                        ],
                    )
                    self.active_message = None
                else:
                    self.active_message = await self.client.send_message(
                        user.id,
                        f"Auto-removal has been {new_state} for {chat.title}.",
                        buttons=[
                            Button.inline("Back", f"channel_{channel_id}".encode())
                        ],
                    )
                await self.show_actions(event, chat_id)
            elif split_data[0] == "viewTopUsers":
                channel_id = int(split_data[1])
                await self.cleanup_admin_engagements(channel_id)
                await self.show_engagement_stats(user, channel_id)
            elif split_data[0] == "sendGlobalMessage":
                if str(user.id) != SUPER_ADMIN_ID:
                    await event.answer(
                        "This feature is only available to super admin.", alert=True
                    )
                    return

                self.states[user.id] = State.AWAITING_GLOBAL_MESSAGE
                await self.client.send_message(
                    user.id,
                    "Please send the message you want to broadcast to all users.\n\n"
                    "You can include:\n"
                    "- Text message\n"
                    "- Image with caption\n"
                    "- Video with caption\n"
                    "- File with caption\n\n"
                    "Use /cancel to abort.",
                    buttons=[Button.inline("Cancel", "cancelGlobalMessage".encode())],
                )
            elif split_data[0] == "cancelGlobalMessage":
                # Explicit cancel for global message via inline button
                self.states[user.id] = State.IDLE
                if hasattr(self, "temp_data"):
                    self.temp_data.pop(user.id, None)
                await self.client.send_message(user.id, "Global message cancelled.")
            elif split_data[0] == "viewGlobalMessages":
                if str(user.id) != SUPER_ADMIN_ID:
                    await event.answer(
                        "This feature is only available to super admin.", alert=True
                    )
                    return

                await self.show_global_messages(user)
            elif split_data[0] == "globalMessagesPage":
                if str(user.id) != SUPER_ADMIN_ID:
                    await event.answer(
                        "This feature is only available to super admin.", alert=True
                    )
                    return

                page = int(split_data[2])
                await self.show_global_messages(user, page)
            elif split_data[0] == "deleteGlobalMessage":
                if str(user.id) != SUPER_ADMIN_ID:
                    await event.answer(
                        "This feature is only available to super admin.", alert=True
                    )
                    return

                message_id = split_data[2]
                await self.delete_global_message(user, message_id)
            elif split_data[0] == "manageGlobalAds":  # NEW ADDITION
                await self.show_global_adspaces(user)
            elif split_data[0] == "addGlobalAdSpace":  # NEW ADDITION
                await self.handle_add_global_adspace(user)
            elif split_data[0] == "removeGlobalAd":  # NEW ADDITION
                ad_id = split_data[2]
                await self.handle_remove_global_adspace(user, ad_id)
            elif split_data[0] == "cancelGlobalAdSpace":
                self.states[user.id] = State.IDLE
                self.temp_data.pop(user.id, None)
                await self.show_global_adspaces(user)
            elif split_data[0] == "spamSettings":
                await self.handle_spam_settings(event)
            elif split_data[0] == "toggleSpam":
                await self.handle_spam_toggle(event)
            elif split_data[0] == "spamViolations":
                await self.handle_spam_violations(event)
            elif split_data[0] == "spamAction":
                await self.handle_spam_action(event)
            elif split_data[0] == "spamSensitivity":
                await self.handle_spam_sensitivity(event)
            elif split_data[0] == "setViolations":
                chat_id = int(split_data[1])
                violations = int(split_data[2])
                await self.update_spam_setting(chat_id, "max_violations", violations)
                await self.handle_spam_settings(event)
            elif split_data[0] == "setAction":
                chat_id = int(split_data[1])
                action = split_data[2]
                await self.update_spam_setting(chat_id, "action", action)
                await self.handle_spam_settings(event)
            elif split_data[0] == "setSensitivity":
                chat_id = int(split_data[1])
                sensitivity = split_data[2]
                await self.update_spam_setting(chat_id, "sensitivity", sensitivity)
                await self.handle_spam_settings(event)
            elif split_data[0] == "schedulerInput":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                self.states[user.id] = State.AWAITING_SCHEDULER_INPUT
                self.temp_data[user.id] = {"chat_id": channel_id}
                buttons = [
                    [
                        Button.inline(
                            "Remove Scheduler", f"removeScheduler_{channel_id}".encode()
                        )
                    ]
                ]
                await self.client.send_message(
                    user,
                    "Please enter the number of days (1-30) for the removal schedule:",
                    buttons=buttons,
                    parse_mode="HTML",
                )
            elif split_data[0] == "notificationInput":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                self.states[user.id] = State.AWAITING_NOTIFICATION_INPUT
                self.temp_data[user.id] = {"chat_id": channel_id}
                buttons = [
                    [
                        Button.inline(
                            "Remove Notifications",
                            f"removeNotifications_{channel_id}".encode(),
                        )
                    ]
                ]
                await self.client.send_message(
                    user,
                    "Please enter the number of hours (1-24) for the notification interval:",
                    buttons=buttons,
                    parse_mode="HTML",
                )
            elif split_data[0] == "removeScheduler":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)

                # Update the channel info to remove scheduler settings
                self.channels_collection.update_one(
                    {"chat_id": channel_id},
                    {
                        "$set": {
                            "scheduled_inactive_removal": False,
                            "scheduler_start_time": None,
                            "inactivity_duration": None,
                        }
                    },
                )
                self.invalidate_channel_cache(channel_id)
                await event.answer(
                    f"Inactive user removal scheduler has been removed for {chat.title}.",
                    alert=True,
                )
                await self.show_actions(event, channel_id)

                # Clear any active message
                if self.active_message is not None:
                    await self.active_message.delete()
                    self.active_message = None
            elif split_data[0] == "removeNotifications":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)

                # Update the channel info to remove notification settings
                self.channels_collection.update_one(
                    {"chat_id": channel_id},
                    {
                        "$set": {
                            "notification_interval": None,
                            "notification_start_time": None,
                            "last_notification_time": None,
                        }
                    },
                )
                self.invalidate_channel_cache(channel_id)
                await event.answer(
                    f"Notification scheduler has been removed for {chat.title}.",
                    alert=True,
                )
                await self.show_actions(event, channel_id)

                # Clear any active message
                if self.active_message is not None:
                    await self.active_message.delete()
                    self.active_message = None
            elif split_data[0] == "checkDeleted":
                try:
                    channel_id = int(split_data[1])
                    page = int(split_data[3]) if len(split_data) > 3 else 1
                    admin_user = user
                    chat = await self.fetch_chat_entity(channel_id)

                    if not chat:
                        error_msg = f"Could not find channel with ID {channel_id}."
                        logger.warning(error_msg)
                        if self.active_message:
                            await self.active_message.edit(error_msg, buttons=[])
                        else:
                            await self.client.send_message(user.id, error_msg)
                        self.active_message = None
                        return

                    # Use count_and_list_category_users to get the count
                    deleted_count, _ = await self.count_and_list_category_users(
                        chat, "deleted"
                    )

                    # --- Remove pagination logic as it's no longer needed ---
                    # page_size = 20
                    # if deleted_count <= 0:
                    #     total_pages = 1
                    #     page = 1
                    # else:
                    #     total_pages = max(1, (deleted_count + page_size - 1) // page_size)
                    #     page = max(1, min(page, total_pages))
                    # start_idx = (page - 1) * page_size
                    # end_idx = min(start_idx + page_size, deleted_count)

                    message: str
                    if deleted_count == 0:
                        message = f"✅ No deleted accounts found in {chat.title}."
                    else:
                        # --- Remove user list generation ---
                        # user_list_details = []
                        # current_page_users = deleted_users_list[start_idx:end_idx]
                        # for i, deleted_user in enumerate(current_page_users):
                        #     name_parts = [deleted_user.first_name]
                        #     if deleted_user.last_name: name_parts.append(deleted_user.last_name)
                        #     full_name = " ".join(filter(None, name_parts))
                        #     username_part = f" (@{deleted_user.username})" if deleted_user.username else ""
                        #     user_number = start_idx + i + 1
                        #     user_list_details.append(f"{user_number}. [Deleted] {full_name}{username_part}")
                        # message_header = (
                        #     f"<b>Total Deleted Accounts: {deleted_count}</b>\n"
                        #     f"<i>Displaying page {page}/{total_pages}</i>\n\n"
                        # )
                        # message_body = "\n".join(user_list_details)
                        # message = message_header + message_body
                        # --- Update message to only show count ---
                        message = f"🧹 Found <b>{deleted_count}</b> deleted account(s) in {chat.title}."

                    buttons = []

                    if deleted_count > 0:
                        try:
                            remove_btn_data = f"removeDeleted_{channel_id}".encode()
                            buttons.append(
                                [
                                    Button.inline(
                                        f"🗑️ Remove {deleted_count} Deleted Accounts",
                                        remove_btn_data,
                                    )
                                ]
                            )
                        except Exception as e:
                            logger.error(
                                "Error creating Remove Deleted button: %s",
                                e,
                                exc_info=True,
                            )

                    # --- Remove navigation buttons ---
                    # if total_pages > 1:
                    #     try:
                    #         nav_row = []
                    #         if page > 1:
                    #             prev_page = page - 1
                    #             prev_data = f"checkDeleted_{channel_id}_page_{prev_page}".encode()
                    #             nav_row.append(Button.inline("⬅️ Previous", prev_data))
                    #         if page < total_pages:
                    #             next_page = page + 1
                    #             next_data = f"checkDeleted_{channel_id}_page_{next_page}".encode()
                    #             nav_row.append(Button.inline("Next ➡️", next_data))
                    #         if nav_row: buttons.append(nav_row)
                    #     except Exception as e:
                    #         logger.error("Error creating navigation buttons: %s", e, exc_info=True)

                    try:
                        back_data = f"channel_{channel_id}".encode()
                        buttons.append([Button.inline("🔙 Back to Channel", back_data)])
                    except Exception as e:
                        logger.error("Error creating Back button: %s", e, exc_info=True)

                    parse_mode = "HTML"
                    try:
                        if self.active_message:
                            edited_message = await self.active_message.edit(
                                text=message, buttons=buttons, parse_mode=parse_mode
                            )
                            self.active_message = edited_message
                        else:
                            self.active_message = await self.client.send_message(
                                admin_user.id,
                                message,
                                buttons=buttons,
                                parse_mode=parse_mode,
                            )
                    except MessageNotModifiedError:
                        logger.info("Message content unchanged, skipping edit.")
                    except (
                        MessageIdInvalidError,
                        MessageAuthorRequiredError,
                        ChannelPrivateError,
                    ) as edit_error:
                        logger.warning(
                            "Failed to edit message (%s), sending new one. Error: %s",
                            type(edit_error).__name__,
                            edit_error,
                        )
                        self.active_message = None  # Clear invalid reference
                        try:
                            # Send a new message as fallback
                            self.active_message = await self.client.send_message(
                                chat_id=admin_user.id,
                                message=message,
                                buttons=buttons,
                                parse_mode=parse_mode,
                            )
                        except Exception as send_error:
                            logger.error(
                                "Fallback send message also failed: %s",
                                send_error,
                                exc_info=True,
                            )
                            self.active_message = None  # Ensure it's None if send fails
                    except Exception as e:
                        logger.error(
                            "Failed to send or edit message: %s", e, exc_info=True
                        )
                        try:
                            await self.client.send_message(
                                admin_user.id,
                                "⚠️ Error displaying deleted accounts list.",
                            )
                        except Exception as report_err:
                            logger.error(
                                "Failed to send error notification: %s", report_err
                            )
                        self.active_message = None
                except ValueError as e:
                    logger.error("Invalid data format in callback query: %s", e)
                    error_message = "❌ Invalid request format."
                    try:
                        if self.active_message:
                            await self.active_message.edit(
                                text=error_message, buttons=[]
                            )
                        else:
                            await self.client.send_message(user.id, error_message)
                    except Exception as report_err:
                        logger.error("Failed to report format error: %s", report_err)
                    finally:
                        self.active_message = None
                except Exception as e:
                    logger.error("Error in checkDeleted handler: %s", e, exc_info=True)
                    error_message = f"❌ An unexpected error occurred: {str(e)}"
                    try:
                        if self.active_message:
                            await self.active_message.edit(
                                text=error_message, buttons=[]
                            )
                        else:
                            await self.client.send_message(user.id, error_message)
                    except Exception as report_error:
                        logger.error(
                            "Failed to report handler error to user: %s",
                            report_error,
                            exc_info=True,
                        )
                    finally:
                        self.active_message = None

            elif split_data[0] == "removeDeleted":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                confirm_message = (
                    "Are you sure you want to remove all deleted accounts now?"
                )
                confirm_buttons = [
                    [
                        Button.inline(
                            "Yes, remove now",
                            f"confirmRemoveDeleted_{channel_id}".encode(),
                        )
                    ],
                    [
                        Button.inline(
                            "No, cancel", f"cancelRemoveDeleted_{channel_id}".encode()
                        )
                    ],
                ]
                if self.active_message:
                    await self.active_message.edit(
                        text=confirm_message, buttons=confirm_buttons
                    )
                else:
                    self.active_message = await self.client.send_message(
                        user.id, confirm_message, buttons=confirm_buttons
                    )

            elif split_data[0] == "confirmRemoveDeleted":
                channel_id = int(split_data[1])
                chat = await self.fetch_chat_entity(channel_id)
                try:
                    removed_count = await self.remove_users(chat, user.id, "deleted")
                    message = f"Removed {removed_count} deleted accounts."
                    buttons = [
                        Button.inline(
                            "🔙 Back to Channel", f"channel_{channel_id}".encode()
                        )
                    ]
                    if self.active_message:
                        await self.active_message.edit(text=message, buttons=[buttons])
                    else:
                        self.active_message = await self.client.send_message(
                            user.id, message, buttons=[buttons]
                        )
                    self.active_message = None  # Clear after action
                except Exception as e:
                    await self.notify_admin_of_error(
                        user.id,
                        f"Error removing deleted accounts from {chat.title}: {e}",
                    )
                    if self.active_message:
                        await self.active_message.delete()  # Clean up confirmation message on error
                    self.active_message = None

            elif split_data[0] == "cancelRemoveDeleted":
                channel_id = int(split_data[1])
                if self.active_message:
                    await self.active_message.edit(
                        text="Deleted account removal cancelled.",
                        buttons=[
                            Button.inline(
                                "🔙 Back to Channel", f"channel_{channel_id}".encode()
                            )
                        ],
                    )
                    self.active_message = None
                else:
                    await self.client.send_message(
                        user.id, "Deleted account removal cancelled."
                    )

            else:
                if self.active_message is not None:
                    await self.active_message.edit(
                        text="Invalid action. Please use /start to initiate a valid action.",
                    )
                    self.active_message = None
                else:
                    self.active_message = await self.client.send_message(
                        user.id,
                        "Invalid action. Please use /start to initiate a valid action.",
                    )
        except ValueError as e:
            await self.notify_admin_of_error(
                user.id,
                f"ValueError: {e}",
            )
        except Exception as e:
            logger.error(f"Error handling callback: {e}")

    async def get_admin_bot_ids(self, chat):
        try:
            chat_id = (
                getattr(chat, "channel_id", None)
                or getattr(chat, "chat_id", None)
                or getattr(chat, "id", None)
            )
            if not chat_id:
                return {self.bot_user_id}
            # Try cache first
            cached_ids = await self.cache_manager.get_admin_ids(chat_id)
            if cached_ids is not None:
                return cached_ids

            # Get fresh admin IDs
            admins = await self.get_participants_safe(
                chat, filter=ChannelParticipantsAdmins()
            )
            if not admins:
                admin_ids = {self.bot_user_id}
            else:
                admin_ids = {
                    adm.id
                    for adm in admins
                    if hasattr(adm, "id") or (hasattr(adm, "bot") or adm.bot)
                }
                admin_ids.add(self.bot_user_id)

            # Cache the results
            await self.cache_manager.set_admin_ids(chat_id, admin_ids)
            return admin_ids

        except Exception as e:
            logger.error(f"Error getting admin IDs: {e}")
            return {self.bot_user_id}

    async def add_filter(
        self, chat_id, filter_name, filter_content, is_media=False, media_id=None
    ):
        try:
            self.filters_collection.update_one(
                {"chat_id": chat_id, "filter_name": filter_name},
                {
                    "$set": {
                        "filter_content": filter_content,
                        "is_media": is_media,
                        "media_id": media_id,
                    }
                },
                upsert=True,
            )
            return True
        except Exception as e:
            logger.error(f"Error adding filter: {e}")
            return False

    async def get_filter(self, chat_id, filter_name):
        try:
            return self.filters_collection.find_one(
                {"chat_id": chat_id, "filter_name": filter_name}
            )
        except Exception as e:
            logger.error(f"Error getting filter: {e}")
            return None

    async def remove_filter(self, chat_id, filter_name):
        try:
            result = self.filters_collection.delete_one(
                {"chat_id": chat_id, "filter_name": filter_name}
            )
            return result.deleted_count > 0
        except Exception as e:
            logger.error(f"Error removing filter: {e}")
            return False

    async def list_filters(self, chat_id):
        try:
            filters = self.filters_collection.find({"chat_id": chat_id})
            return [f"{filter['filter_name']}" for filter in filters]
        except Exception as e:
            logger.error(f"Error listing filters: {e}")
            return []

    def generate_progress_bar(self, percent, total_width=20):
        filled_length = int(round(total_width * percent / 100))
        bar = "█" * filled_length + "-" * (total_width - filled_length)
        return f"[{bar}] {percent:.0f}%"

    async def send_progress_update(
        self,
        user_id: int,
        current_progress_message: Optional[types.Message],
        current_count: int,
        total_count: int,
        action_description: str,
    ) -> Optional[types.Message]:
        """
        Sends or edits a message to show the progress of a task.

        Args:
            user_id: The ID of the user to send the progress to.
            current_progress_message: The existing message object to edit, if any.
            current_count: The number of items processed so far.
            total_count: The total number of items to process.
            action_description: A string describing the action in progress (e.g., "User removal", "Global message broadcast").

        Returns:
            The sent or edited message object, or None if sending failed.
        """
        try:
            percent_complete = (
                (current_count / total_count) * 100 if total_count > 0 else 0
            )
            progress_bar = self.generate_progress_bar(percent_complete)
            progress_text = f"{action_description} progress: {progress_bar} ({current_count}/{total_count})"

            if current_progress_message:
                try:
                    return await self.client.edit_message(
                        current_progress_message, progress_text
                    )
                except MessageNotModifiedError:
                    return current_progress_message  # No change, return original
                except Exception as e_edit:
                    logger.debug(
                        f"Failed to edit progress message, sending new one: {e_edit}"
                    )
                    # Fall through to send a new message if editing fails for other reasons

            return await self.safe_send_message(user_id, progress_text)

        except Exception as e:
            logger.error(f"Error sending progress update for {action_description}: {e}")
            return current_progress_message  # Return original message on error to avoid losing it

    async def fetch_inactive_users(self, participants, chat, daily=False):
        try:
            logger.info(
                f"Starting fetch_inactive_users for chat ID: {chat.id}, daily={daily}"
            )
            logger.info(f"Total participants to check: {len(participants)}")

            admin_ids = await self.get_admin_bot_ids(chat)
            admin_ids.add(self.bot_user_id)
            logger.info(f"Admin IDs: {admin_ids}")

            if daily:
                logger.info("Using daily_engagement_collection")
                engaged_users = self.daily_engagement_collection.find(
                    {"chat_id": chat.id}
                )
            else:
                logger.info("Using engaged_users_collection")
                engaged_users = self.engaged_users_collection.find({"chat_id": chat.id})

            engaged_user_ids = {user["user_id"] for user in engaged_users}
            logger.info(f"Engaged user IDs count: {len(engaged_user_ids)}")

            inactive_users = [
                participant
                for participant in participants
                if participant.id not in admin_ids
                and participant.id not in engaged_user_ids
            ]

            logger.info(f"Identified {len(inactive_users)} inactive users")
            return inactive_users
        except Exception as e:
            logger.error(f"Error fetching inactive users: {e}", exc_info=True)
            return []

    async def remove_users(self, chat, admin_user_id, categories):
        try:
            # First check if bot has admin rights
            bot_participant = await self.client.get_permissions(chat, self.bot_user_id)
            if not bot_participant.is_admin:
                await self.safe_send_message(
                    admin_user_id,
                    "Bot needs admin permissions to remove users. Please make the bot an admin and try again.",
                )
                return

            admin_ids = await self.get_admin_bot_ids(chat)
            if admin_ids is None:
                admin_ids = set()
            if isinstance(categories, str):
                categories = [categories]
            admin_ids.add(admin_user_id)
            chat_title = chat.title if hasattr(chat, "title") else "No Title"

            to_remove_list = []

            participants = await self.get_participants_safe(chat)
            if not participants:
                return

            for category in categories:
                if category == "inactive":
                    inactive_users = await self.fetch_inactive_users(
                        participants, chat, daily=False
                    )
                    to_remove_list.extend(inactive_users)
                else:
                    to_remove_list.extend(
                        user
                        for user in participants
                        if self.should_remove_user(user, admin_ids, category)
                    )

            if not to_remove_list:
                await self.safe_send_message(
                    admin_user_id,
                    "There are no users to remove in the selected categories.",
                )
                return

            to_remove_set = set(user.id for user in to_remove_list)
            total = len(to_remove_set)

            removed_count = 0
            progress_message: Optional[types.Message] = (
                None  # Initialize progress_message
            )
            progress_interval = max(
                1, total // 20
            )  # Update more frequently for better UX, e.g., every 5%

            # Send initial message
            if total > 0:
                progress_message = await self.safe_send_message(
                    admin_user_id, f"Starting removal of {total} users..."
                )

            for i, participant_user_id in enumerate(to_remove_set, 1):
                try:
                    await self.client.kick_participant(chat, participant_user_id)
                    self.removed_users_collection.insert_one(
                        {
                            "chat_id": int(chat.id),
                            "user_id": int(participant_user_id),
                            "category": ",".join(categories),
                            "removal_time": datetime.now(timezone.utc),
                            "chat_title": chat_title,
                        }
                    )
                    removed_count += 1

                    if (i % progress_interval == 0) or (i == total):
                        progress_message = await self.send_progress_update(
                            admin_user_id, progress_message, i, total, "User removal"
                        )

                except (  # type: ignore
                    ChatAdminRequiredError,
                    UserKickedError,
                    UserNotParticipantError,
                ) as e:
                    await self.notify_admin_of_error(
                        admin_user_id,
                        f"Failed to remove {participant_user_id} - admin permissions are required.",
                    )
                    logger.error(
                        f"Error removing participant {participant_user_id}: {e}"
                    )
                    continue
                except Exception as e:
                    logger.error(
                        f"Error removing participant {participant_user_id}: {e}"
                    )

            # Send completion message to admin
            self.active_message = await self.safe_send_message(
                admin_user_id,
                f"Removal completed. {removed_count}/{total} users removed from selected categories.",
                buttons=[Button.inline("Back", "back".encode())],
            )

            # Also send the same message to the group/channel
            try:
                await self.safe_send_message(
                    chat.id,
                    f"Removal completed. {removed_count}/{total} users removed.",
                )
            except Exception as e:
                logger.error(
                    f"Failed to send completion message to group {chat.id}: {e}"
                )

            if "inactive" in categories:
                self.engaged_users_collection.delete_many({"chat_id": chat.id})

            return removed_count
        except Exception as e:
            logger.error(f"Error removing users: {e}")
            raise e

    def should_remove_user(self, participant, admin_ids, category):
        """Check if a user should be removed based on the category and if they are not an admin."""
        try:
            if participant.id in admin_ids:
                return False
            if category == "deleted" and participant.deleted:
                return True
            if category == "hidden" and not participant.username:
                return True
            if category == "bots" and participant.bot:
                return False
            if category == "scam" and participant.scam:
                return True
            if category == "fake" and participant.fake:
                return True
            return False
        except Exception as e:
            logger.error(f"Error checking if user should be removed: {e}")

    async def request_search_phrase(self, user, chat):
        try:
            await self.client.send_message(
                user,
                f"Please type the search phrase for {chat.title}.",
                buttons=[Button.inline("Cancel", f"cancel_search_{chat.id}".encode())],
            )
            self.states[user.id] = State.AWAITING_SEARCH_PHRASE
        except Exception as e:
            logger.error(f"Error requesting search phrase: {e}")

    async def process_search(self, event):
        try:
            message = event.message.text
            user = await event.get_sender()
            chat = await self.fetch_chat_entity(self.selected_chat_id)

            state = self.states.get(user.id)
            if state != State.AWAITING_SEARCH_PHRASE:
                await self.client.send_message(
                    user,
                    "No active search in progress. Please use /start to initiate again.",
                )
                return

            participants = await self.get_participants_safe(chat)
            matching_users = [
                u
                for u in participants
                if message.lower() in (u.username or "").lower()
                or message.lower() in (u.first_name or "").lower()
            ]
            self.matching_users[user.id] = matching_users
            await self.show_search_results(user, chat, 0)
            self.states[user.id] = State.IDLE
        except Exception as e:
            logger.error(f"Error processing search: {e}")

    async def show_search_results(self, user, chat, page):
        try:
            start_index = page * TOTAL_ITEMS_PER_PAGE
            end_index = start_index + TOTAL_ITEMS_PER_PAGE
            matching_users = self.matching_users.get(user.id, [])[start_index:end_index]

            buttons = [
                [
                    Button.inline(
                        f"Remove {u.first_name or u.username}",
                        f"remove_user_{u.id}_{chat.id}".encode(),
                    )
                ]
                for u in matching_users
            ]
            if end_index < len(self.matching_users.get(user.id, [])):
                buttons.append([Button.inline("▶️ Next", f"next_{page+1}")])
            if page > 0:
                buttons.append([Button.inline("◀️ Previous", f"prev_{page-1}")])

            if user.id in self.last_search_message:
                await self.client.edit_message(
                    user.id,
                    self.last_search_message[user.id],
                    f"Showing results <b>{start_index+1} to {end_index}</b> of <b>{len(self.matching_users[user.id])}</b>",
                    buttons=buttons,
                    parse_mode="HTML",
                )
            else:
                message = await self.client.send_message(
                    user,
                    f"Showing results <b>{start_index+1} to {end_index}</b> of <b>{len(self.matching_users[user.id])}</b>",
                    buttons=buttons,
                    parse_mode="HTML",
                )
                self.last_search_message[user.id] = message.id
        except Exception as e:
            logger.error(f"Error showing search results: {e}")

    async def handle_flood_wait(self, e):
        logger.warning(f"Flood wait error: sleeping for {e.seconds} seconds.")
        await asyncio.sleep(e.seconds)

    async def get_participants_safe(self, chat, filter=None):
        try:
            logger.info(f"Starting get_participants_safe for chat ID: {chat.id}")
            offset = 0
            limit = 200
            all_participants = []

            while self.is_running:
                logger.info(f"Fetching participants: offset={offset}, limit={limit}")
                participants = await self.client(
                    GetParticipantsRequest(
                        channel=chat,
                        filter=filter if filter else ChannelParticipantsRecent(),
                        offset=offset,
                        limit=limit,
                        hash=0,
                    )
                )
                all_participants.extend(participants.users)
                logger.info(
                    f"Fetched {len(participants.users)} participants (total: {len(all_participants)})"
                )
                if len(participants.users) < limit:
                    break
                offset += len(participants.users)
            await asyncio.sleep(1)
            logger.info(
                f"Completed get_participants_safe with {len(all_participants)} participants"
            )
            return all_participants
        except FloodWaitError as e:
            logger.error(f"FloodWaitError in get_participants_safe: {e}")
            await self.handle_flood_wait(e)
            return []
        except Exception as e:
            logger.error(f"Error in get_participants_safe: {e}", exc_info=True)
            return []

    async def stop_scheduler(self):
        if self.scheduler_initialized:
            self.stop_event.set()
            if hasattr(self, "scheduler_task"):
                await self.scheduler_task
            self.scheduler_initialized = False
            logger.debug("SCHEDULER TASK STOPPED")

    async def run(self):
        try:
            await self.initialize()
            await self.client.run_until_disconnected()
            logger.debug("BOT STARTED RUNNING")
        except (RpcCallFailError, RpcMcgetFailError, AuthKeyUnregisteredError) as e:
            logger.error(f"RPC error: {e}")
            await self.client.disconnect()
        except Exception as e:
            logger.error(f"Error running the bot: {e}")
        finally:
            await self.stop_scheduler()

    async def remove_ad_space(self, user, chat):
        try:
            self.ad_spaces_collection.update_one(
                {"chat_id": chat.id},
                {
                    "$set": {
                        "is_active": False,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            self.invalidate_ad_cache(chat.id)
            self.active_message = await self.client.send_message(
                user.id,
                "Ad space marked as inactive successfully!",
                buttons=[Button.inline("Back", "back".encode())],
            )
            self.states[user.id] = State.IDLE
            self.temp_data.pop(user.id, None)
        except Exception as e:
            logger.error(f"Error marking ad space as inactive: {e}")

    async def remove_global_ad_space(self, user):
        try:
            self.ad_spaces_collection.update_one(
                {"is_global": True, "rented_by": int(SUPER_ADMIN_ID)},
                {
                    "$set": {
                        "is_active": False,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            self.invalidate_ad_cache("global")
            self.active_message = await self.client.send_message(
                user.id,
                "Global ad space marked as inactive successfully!",
                buttons=[Button.inline("Back", "back".encode())],
            )
            self.states[user.id] = State.IDLE
            self.temp_data.pop(user.id, None)
        except Exception as e:
            logger.error(f"Error marking global ad space as inactive: {e}")

    async def rent_ad_space(self, user, chat):
        try:
            self.active_message = await self.client.send_message(
                user.id,
                "Please enter the label for your ad button:",
                buttons=[Button.inline("Cancel", f"cancelAdRental_{chat.id}".encode())],
            )
            self.states[user.id] = State.AWAITING_AD_LABEL
            self.temp_data[user.id] = {"chat_id": chat.id}
        except Exception as e:
            logger.error(f"Error initiating ad space rental: {e}")

    async def rent_global_ad_space(self, user):
        try:
            if str(user.id) != SUPER_ADMIN_ID:
                await self.client.send_message(
                    user.id,
                    "Only super admin can set global ad space.",
                    buttons=[Button.inline("Back", "back".encode())],
                )
                return

            self.active_message = await self.client.send_message(
                user.id,
                "Please enter the label for your global ad button:",
                buttons=[
                    Button.inline(
                        "Cancel", f"cancelGlobalAdRental_{str(user.id)}".encode()
                    )
                ],
            )
            self.states[user.id] = State.AWAITING_AD_LABEL
            self.temp_data[user.id] = {"is_global": True}
        except Exception as e:
            logger.error(f"Error initiating global ad space rental: {e}")

    async def handle_ad_label_input(self, event):
        user = await event.get_sender()
        ad_label = event.text.strip()[:32]

        if not ad_label:
            cancel_button = (
                f"cancelAdRental_{self.temp_data[user.id]['chat_id']}"
                if "chat_id" in self.temp_data[user.id]
                else f"cancelGlobalAdRental_{str(user.id)}"
            )
            await self.client.send_message(
                user.id,
                "Please provide a valid label for your ad button.",
                buttons=[Button.inline("Cancel", cancel_button.encode())],
            )
            return

        if len(ad_label) > 32:
            cancel_button = (
                f"cancelAdRental_{self.temp_data[user.id]['chat_id']}"
                if "chat_id" in self.temp_data[user.id]
                else f"cancelGlobalAdRental_{str(user.id)}"
            )
            await self.client.send_message(
                user.id,
                "The label is too long. Please provide a label with 32 characters or less.",
                buttons=[Button.inline("Cancel", cancel_button.encode())],
            )
            return

        # Check if label already exists
        is_global = self.temp_data[user.id].get("is_global_new", False)
        chat_id = self.temp_data[user.id].get("chat_id")

        if is_global:
            existing_ad = self.global_adspaces_collection.find_one(
                {"ad_label": ad_label, "is_active": True}
            )
        else:
            existing_ad = self.ad_spaces_collection.find_one(
                {"ad_label": ad_label, "chat_id": chat_id, "is_active": True}
            )

        if existing_ad:
            cancel_button = (
                f"cancelAdRental_{chat_id}"
                if chat_id
                else f"cancelGlobalAdRental_{str(user.id)}"
            )
            await self.client.send_message(
                user.id,
                "This label is already in use. Please choose a different label.",
                buttons=[Button.inline("Cancel", cancel_button.encode())],
            )
            return

        self.temp_data[user.id]["ad_label"] = ad_label
        cancel_button = (
            f"cancelAdRental_{self.temp_data[user.id]['chat_id']}"
            if "chat_id" in self.temp_data[user.id]
            else f"cancelGlobalAdRental_{str(user.id)}"
        )
        self.active_message = await self.client.send_message(
            user.id,
            "Great! Now please enter the URL for your ad. Please enter the full URL "
            "(e.g. https://bae.com)",
            buttons=[Button.inline("Cancel", cancel_button.encode())],
        )
        self.states[user.id] = State.AWAITING_AD_URL

    async def handle_ad_url_input(self, event):
        user = await event.get_sender()
        ad_url = event.text.strip()
        is_global_new = self.temp_data[user.id].get("is_global_new", False)
        chat_id = self.temp_data[user.id].get("chat_id")

        if not validators.url(ad_url):
            cancel_button = (
                "cancelGlobalAdSpace" if is_global_new else f"cancelAdRental_{chat_id}"
            )
            await self.client.send_message(
                user.id,
                "Please provide a valid URL (e.g. https://www.baebot.tech)",
                buttons=[Button.inline("Cancel", cancel_button)],
            )
            return

        ad_label = self.temp_data[user.id]["ad_label"]
        ad_label = re.sub(r"\*+", "", ad_label)
        ad_label = " ".join(ad_label.split())
        ad_label = ad_label[:32]

        update_query = {
            "ad_label": ad_label,
            "ad_url": ad_url,
            "rented_by": user.id,
            "is_active": True,
            "rented_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
            "total_clicks": 0,
        }

        if is_global_new:
            self.global_adspaces_collection.insert_one(update_query)
            self.invalidate_global_ads_cache()
            success_message = "New global adspace has been added successfully!"
        else:
            update_query["chat_id"] = chat_id
            self.ad_spaces_collection.update_one(
                {"chat_id": chat_id}, {"$set": update_query}, upsert=True
            )
            success_message = "Adspace has been set successfully!"

        self.active_message = await self.client.send_message(
            user.id, success_message, buttons=[Button.inline("Back", "back")]
        )

        self.states[user.id] = State.IDLE
        self.temp_data.pop(user.id, None)

    async def get_ad_details(self, chat_id):
        if chat_id in self.ad_cache and self.ad_cache[chat_id]["expiry"] > datetime.now(
            timezone.utc
        ):
            return self.ad_cache[chat_id]["ad_label"], self.ad_cache[chat_id]["ad_url"]

        ad_space = self.ad_spaces_collection.find_one(
            {"chat_id": chat_id, "is_active": True}
        )
        if ad_space:
            ad_label = ad_space.get("ad_label")
            ad_url = ad_space.get("ad_url")
            # Update cache
            self.ad_cache[chat_id] = {
                "ad_label": ad_label,
                "ad_url": ad_url,
                "ad_id": ad_space["_id"],
                "expiry": datetime.now(timezone.utc)
                + timedelta(seconds=self.ad_cache_expiry),
            }
            return ad_label, ad_url
        return None, None

    async def get_global_ad_details(self):
        """Get all active global ad details with caching."""
        try:
            if "global_ads" in self.ad_cache and self.ad_cache["global_ads"][
                "expiry"
            ] > datetime.now(timezone.utc):
                ads = self.ad_cache["global_ads"]["ads"]
                return ads

            global_ads_from_db = list(
                self.global_adspaces_collection.find({"is_active": True})
            )
            if not global_ads_from_db:
                logger.info("No active global ads found in database")
                return []

            # Cache the results
            ads = [
                (ad["ad_label"], ad["ad_url"], ad["_id"]) for ad in global_ads_from_db
            ]
            self.ad_cache["global_ads"] = {
                "ads": ads,
                "expiry": datetime.now(timezone.utc)
                + timedelta(seconds=self.ad_cache_expiry),
            }
            return ads
        except Exception as e:
            logger.error(f"Error fetching global ad details: {e}", exc_info=True)
            return None

    async def get_channel_info(self, chat_id):
        """Modified to ensure spam settings exist"""
        if chat_id in self.channel_cache and self.channel_cache[chat_id][
            "expiry"
        ] > datetime.now(timezone.utc):
            return self.channel_cache[chat_id]["data"]

        channel_info = self.channels_collection.find_one({"chat_id": chat_id})
        if channel_info:
            if "spam_settings" not in channel_info:
                self.channels_collection.update_one(
                    {"chat_id": chat_id},
                    {"$set": {"spam_settings": self.default_spam_settings}},
                )
                channel_info["spam_settings"] = self.default_spam_settings

            self.channel_cache[chat_id] = {
                "data": channel_info,
                "expiry": datetime.now(timezone.utc)
                + timedelta(seconds=self.channel_cache_expiry),
            }
        return channel_info

    async def get_user_info(self, user_id):
        if user_id in self.user_info_cache and self.user_info_cache[user_id][
            "expiry"
        ] > datetime.now(timezone.utc):
            return self.user_info_cache[user_id]["data"]

        user_info = self.info_collection.find_one({"admin_id": user_id})
        if user_info:
            self.user_info_cache[user_id] = {
                "data": user_info,
                "expiry": datetime.now(timezone.utc)
                + timedelta(seconds=self.user_info_cache_expiry),
            }
        return user_info

    def invalidate_channel_cache(self, chat_id):
        if chat_id in self.channel_cache:
            del self.channel_cache[chat_id]

    def invalidate_user_cache(self, user_id):
        if user_id in self.user_info_cache:
            del self.user_info_cache[user_id]

    def invalidate_ad_cache(self, chat_id):
        if chat_id in self.ad_cache:
            del self.ad_cache[chat_id]

    async def get_top_users(self, chat_id):
        try:
            chat_id = int(chat_id)

            pipeline = [
                {"$match": {"chat_id": chat_id}},
                {"$sort": {"engagement_count": -1}},
                {"$limit": 10},
                {
                    "$project": {
                        "_id": 0,
                        "user_id": 1,
                        "engagement_count": 1,
                        "last_engaged": 1,
                    }
                },
            ]

            top_users = list(self.engaged_users_collection.aggregate(pipeline))

            for user in top_users:
                user["user_id"] = int(user["user_id"])

            return top_users

        except Exception as e:
            logger.error(f"Error fetching top users for chat {chat_id}: {e}")
            return []

    async def show_top_users(self, user, chat_id):
        try:
            chat_id = int(chat_id)
            top_users = await self.get_top_users(chat_id)
            if not top_users:
                msg = "No engagement data available for this channel yet."
                return await self.client.send_message(
                    user.id,
                    msg,
                    buttons=[Button.inline("Back", f"channel_{chat_id}".encode())],
                )

            message = "<b>Top 10 Active Users</b>\n\n"
            number_emojis = [
                "1",
                "2",
                "3",
                "4",
                "5",
                "6",
                "7",
                "8",
                "9",
                "10",
            ]

            for idx, user_data in enumerate(top_users):
                try:
                    user_id = user_data["user_id"]
                    user_entity = await self.fetch_chat_entity(user_id)
                    if not user_entity:
                        continue

                    username = user_entity.username or f"User{user_id}"
                    message += (
                        f"{number_emojis[idx]} <b>@{username}</b> - "
                        f"<b>{user_data['engagement_count']}</b> Points\n"
                    )

                except Exception as e:
                    logger.error(f"Error formatting user {user_id}: {e}")
                    continue

            message += "\n<i>Note: Engagement counts include messages and reactions</i>"

            await self.client.send_message(
                user.id,
                message,
                parse_mode="html",
                buttons=[Button.inline("Back", f"channel_{chat_id}".encode())],
            )

        except Exception as e:
            logger.error(f"Error showing top users: {e}")
            await self.client.send_message(
                user.id,
                "An error occurred while fetching top users.",
                buttons=[Button.inline("Back", f"channel_{chat_id}".encode())],
            )

    async def get_bot_profile_photo(self):
        """
        Fetches and caches the bot's profile photo.
        Returns the photo file or None if unavailable.
        """
        try:
            # Check if we have a cached photo that hasn't expired
            if (
                self.bot_profile_photo
                and self.bot_photo_cache_expiry
                and self.bot_photo_cache_expiry > datetime.now(timezone.utc)
            ):
                return self.bot_profile_photo

            # Fetch bot info and profile photos
            bot_info = await self.client.get_me()
            bot_profile_photos = await self.client.get_profile_photos(bot_info)

            if bot_profile_photos and len(bot_profile_photos) > 0:
                # Cache the first profile photo
                self.bot_profile_photo = bot_profile_photos[0]
                self.bot_photo_cache_expiry = datetime.now(timezone.utc) + timedelta(
                    seconds=self.BOT_PHOTO_CACHE_DURATION
                )
                return self.bot_profile_photo

            return None
        except Exception as e:
            logger.error(f"Error fetching bot profile photo: {e}")
            return None

    async def cleanup_admin_engagements(self, chat_id):
        """Remove engagement records for users who are now admins."""
        try:
            chat = await self.fetch_chat_entity(chat_id)
            admin_ids = await self.get_admin_bot_ids(chat)

            result = self.engaged_users_collection.delete_many(
                {"chat_id": chat_id, "user_id": {"$in": list(admin_ids)}}
            )

            if result.deleted_count > 0:
                logger.info(
                    f"Removed {result.deleted_count} admin engagement records from chat {chat_id}"
                )

        except Exception as e:
            logger.error(f"Error cleaning up admin engagements: {e}")

    async def handle_global_message(self, event):
        """Handle the global message input from super admin."""
        try:
            user = await event.get_sender()
            if str(user.id) != SUPER_ADMIN_ID:
                return

            if event.media:
                # Handle media message with optional caption
                caption = event.message.message if event.message else None
                message_id, success_count, fail_count = await self.broadcast_message(
                    event.media, caption
                )
            else:
                # Handle text-only message
                message_id, success_count, fail_count = await self.broadcast_message(
                    None, event.text
                )

            self.states[user.id] = State.IDLE
            await self.client.send_message(
                user.id,
                f"Global message broadcast completed.\nDelivered: {success_count}\nFailed: {fail_count}",
                buttons=[
                    [
                        Button.inline(
                            "View Global Messages", "viewGlobalMessages".encode()
                        )
                    ],
                    [Button.inline("Back", "back".encode())],
                ],
            )

        except Exception as e:
            logger.error(f"Error handling global message: {e}")
            await self.client.send_message(
                user.id,
                "An error occurred while sending the global message.",
                buttons=[Button.inline("Back", "back".encode())],
            )

    async def broadcast_message(self, media, text=None):
        """Send message to all users in the database."""
        try:
            all_users = self.info_collection.find({}, {"admin_id": 1})
            success_count = 0
            fail_count = 0

            # Generate a unique ID for this global message
            message_id = str(datetime.now(timezone.utc).timestamp())

            # Store details about this global message
            message_data = {
                "message_id": message_id,
                "text": text,
                "has_media": bool(media),
                "sent_at": datetime.now(timezone.utc),
                "success_count": 0,
                "fail_count": 0,
            }

            # If there's media, we can only store a reference since media files are binary
            if media:
                message_data["media_type"] = str(type(media).__name__)

            self.global_messages_collection.insert_one(message_data)

            for user_doc in all_users:
                user_id = user_doc.get("admin_id")
                try:
                    if media:
                        await self.client.send_file(
                            user_id,
                            file=media,
                            caption=text,
                            parse_mode="HTML",
                        )
                    else:
                        await self.client.send_message(
                            user_id,
                            text,
                            parse_mode="HTML",
                        )
                    success_count += 1
                    await asyncio.sleep(0.1)  # Rate limiting
                except Exception as e:
                    logger.error(f"Failed to send message to user {user_id}: {e}")
                    fail_count += 1

            # Update the global message record with final counts
            self.global_messages_collection.update_one(
                {"message_id": message_id},
                {"$set": {"success_count": success_count, "fail_count": fail_count}},
            )

            logger.info(
                f"Broadcast completed. Success: {success_count}, Failed: {fail_count}"
            )
            return message_id, success_count, fail_count

        except Exception as e:
            logger.error(f"Error in broadcast_message: {e}")
            raise

    async def track_ad_click(self, ad_space_id, user_id, chat_id=None, is_global=False):
        """Track when a user clicks an ad."""
        try:
            click_time = datetime.now(timezone.utc)
            click_data = {
                "ad_space_id": ad_space_id,
                "user_id": user_id,
                "clicked_at": click_time,
            }

            # Add chat_id for tracking clicks per channel
            if chat_id:
                click_data["chat_id"] = chat_id

            # Insert click record
            self.ad_clicks_collection.insert_one(click_data)

            # Update total clicks based on whether it's global or channel-specific
            if is_global:
                self.global_adspaces_collection.update_one(
                    {"_id": ad_space_id}, {"$inc": {"total_clicks": 1}}
                )
            else:
                self.ad_spaces_collection.update_one(
                    {"_id": ad_space_id}, {"$inc": {"total_clicks": 1}}
                )

        except Exception as e:
            logger.error(f"Error tracking ad click: {e}")

    async def create_ad_buttons(self, ad_label, ad_url, is_global=False, chat_id=None):
        """Create buttons with click tracking."""
        try:
            if is_global:
                global_ads_list = (
                    await self.get_global_ad_details()
                )  # Renamed to avoid confusion
                if global_ads_list is None:  # Error case
                    logger.error("Failed to get global ad details for button creation.")
                    return []
                if not global_ads_list:  # No ads found
                    return []

                buttons = []
                for ad_tuple in global_ads_list:  # Renamed loop variable
                    if ad_tuple and len(ad_tuple) == 3:  # Ensure ad_tuple is valid
                        ad_disp_label, _, ad_id_obj = ad_tuple  # Unpack safely
                        callback_data = f"adclick_global_{ad_id_obj}_{chat_id}"
                        buttons.append(
                            [Button.inline(ad_disp_label, callback_data.encode())]
                        )
                    else:
                        logger.warning(f"Skipping invalid global ad data: {ad_tuple}")
                return buttons
            else:
                if not ad_label or not ad_url:
                    return None
                # For non-global ads, find the ad_id to use in callback
                ad_space = self.ad_spaces_collection.find_one(
                    {"chat_id": chat_id, "ad_label": ad_label, "is_active": True}
                )
                if not ad_space:
                    logger.warning(
                        f"Ad space not found for chat {chat_id} and label {ad_label}"
                    )
                    return [
                        [Button.url(ad_label, ad_url)]
                    ]  # Fallback to direct URL if ad_id not found

                ad_id_for_callback = ad_space["_id"]
                callback_data = f"adclick_{chat_id}_{ad_id_for_callback}"
                return [[Button.inline(ad_label, callback_data.encode())]]

        except Exception as e:
            logger.error(f"Error creating ad buttons: {e}", exc_info=True)
            return None

    async def show_global_adspaces(self, user):
        """Show list of global adspaces with detailed stats."""
        try:
            if str(user.id) != SUPER_ADMIN_ID:
                return

            global_ads = list(self.global_adspaces_collection.find({"is_active": True}))

            buttons = [
                [
                    Button.inline(
                        "Add New Global Adspace",
                        f"addGlobalAdSpace_{user.id}".encode(),
                    )
                ]
            ]

            if global_ads:
                message = "<b>🌐 Global Adspaces Overview</b>\n\n"
                for idx, ad in enumerate(global_ads, 1):
                    message += f"📊 <b>Adspace #{idx}</b>\n"
                    message += f"Label: <b>{ad['ad_label']}</b>\n"
                    message += f"URL: {ad['ad_url']}\n"

                    # Get total clicks across all channels
                    total_clicks = self.ad_clicks_collection.count_documents(
                        {"ad_space_id": ad["_id"]}
                    )

                    message += f"Total Clicks: {total_clicks}\n\n"

                    # Get clicks per channel
                    channel_clicks = self.ad_clicks_collection.aggregate(
                        [
                            {"$match": {"ad_space_id": ad["_id"]}},
                            {"$group": {"_id": "$chat_id", "clicks": {"$sum": 1}}},
                        ]
                    )

                    message += "<b>Clicks by Channel:</b>\n"
                    for channel in channel_clicks:
                        chat_id = channel["_id"]
                        if chat_id:
                            # Get channel title if available
                            channel_info = self.channels_collection.find_one(
                                {"chat_id": chat_id}
                            )
                            channel_name = (
                                channel_info.get("title", str(chat_id))
                                if channel_info
                                else str(chat_id)
                            )
                            message += f"- {channel_name}: {channel['clicks']} clicks\n"

                    message += (
                        f"\nCreated: {ad['rented_at'].strftime('%Y-%m-%d %H:%M UTC')}\n"
                    )
                    message += (
                        f"Last Updated: {ad['updated_at'].strftime('%Y-%m-%d %H:%M UTC')}"
                        f"\n\n"
                    )

                    buttons.append(
                        [
                            Button.inline(
                                f"❌ Remove Adspace #{idx}",
                                f"removeGlobalAd_{user.id}_{str(ad['_id'])}",
                            )
                        ]
                    )
            else:
                message = (
                    "🔍 No active global adspaces found.\n\n"
                    "Click 'Add New Global Adspace' to create one!"
                )

            buttons.append([Button.inline("🔙 Back to Menu", "back")])

            await self.client.send_message(
                user.id, message, parse_mode="HTML", buttons=buttons, link_preview=False
            )

        except Exception as e:
            logger.error(f"Error showing global adspaces: {e}")

    async def handle_add_global_adspace(self, user):
        """Start process to add new global adspace."""
        try:
            self.active_message = await self.client.send_message(
                user.id,
                "Please enter the label for your new global ad button:",
                buttons=[
                    Button.inline("Cancel", f"cancelGlobalAdSpace_{user.id}".encode())
                ],
            )
            self.states[user.id] = State.AWAITING_AD_LABEL
            self.temp_data[user.id] = {"is_global_new": True}
        except Exception as e:
            logger.error(f"Error initiating global ad addition: {e}")

    async def handle_remove_global_adspace(self, user, ad_id):
        """Hide a global adspace and invalidate cache."""
        try:
            self.global_adspaces_collection.update_one(
                {"_id": ObjectId(ad_id)},
                {
                    "$set": {
                        "is_active": False,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            self.invalidate_global_ads_cache()
            await self.show_global_adspaces(user)
        except Exception as e:
            logger.error(f"Error removing global adspace: {e}")

    def invalidate_global_ads_cache(self):
        """Invalidate the cache for global ads."""
        if "global_ads" in self.ad_cache:
            del self.ad_cache["global_ads"]

    async def track_daily_engagement(self, chat_id: int, user_id: int):
        """Track user engagement with automatic 24h reset."""
        try:
            now = datetime.now(timezone.utc)
            reset_time = now + timedelta(seconds=DAILY_RESET_INTERVAL)

            # Upsert the engagement record
            result = self.daily_engagement_collection.update_one(
                {"chat_id": chat_id, "user_id": user_id},
                {
                    "$inc": {"engagement_count": 1},
                    "$setOnInsert": {"reset_time": reset_time, "first_engaged": now},
                    "$set": {"last_engaged": now},
                },
                upsert=True,
            )

            logger.debug(f"Tracked engagement for user {user_id} in chat {chat_id}")
            return result.modified_count > 0 or result.upserted_id is not None
        except Exception as e:
            logger.error(f"Error tracking daily engagement: {e}")
            return False

    async def get_daily_top_users(self, chat_id: int, limit: int = 10):
        """Get top users for the current 24h period."""
        try:
            pipeline = [
                {"$match": {"chat_id": chat_id}},
                {"$sort": {"engagement_count": -1}},
                {"$limit": limit},
                {
                    "$project": {
                        "_id": 0,
                        "user_id": 1,
                        "engagement_count": 1,
                        "last_engaged": 1,
                        "first_engaged": 1,
                    }
                },
            ]

            top_users = list(self.daily_engagement_collection.aggregate(pipeline))
            return top_users
        except Exception as e:
            logger.error(f"Error fetching daily top users for chat {chat_id}: {e}")
            return []

    async def track_engagement(self, chat_id: int, user_id: int):
        """Track user engagement in both collections."""
        try:
            self.engaged_users_collection.update_one(
                {"user_id": user_id, "chat_id": chat_id},
                {
                    "$inc": {"engagement_count": 1},
                    "$set": {"last_engaged": datetime.now(timezone.utc)},
                },
                upsert=True,
            )
        except Exception as e:
            logger.error(f"Error tracking engagement: {e}")

    async def handle_user_engagement(self, chat_id: int, user_id: int):
        """Handle user engagement in both collections."""
        try:
            chat = await self.fetch_chat_entity(chat_id)
            admin_ids = await self.get_admin_bot_ids(chat)

            if user_id in admin_ids:
                return

            await self.track_engagement(chat_id, user_id)

            await self.track_daily_engagement(chat_id, user_id)

        except Exception as e:
            logger.error(f"Error handling user engagement: {e}")

    async def show_engagement_stats(self, user, chat_id):
        try:
            chat_id = int(chat_id)
            daily_top = await self.get_daily_top_users(chat_id)
            if not daily_top:
                return await self.client.send_message(
                    user.id,
                    "No activity recorded in this channel in the last 24 hours.",
                    buttons=[Button.inline("Back", f"channel_{chat_id}".encode())],
                )

            message = "<b>Top 10 Daily Active Users</b>\n\n"
            number_emojis = [
                "1",
                "2",
                "3",
                "4",
                "5",
                "6",
                "7",
                "8",
                "9",
                "10",
            ]

            for idx, user_data in enumerate(daily_top):
                try:
                    user_id = user_data["user_id"]
                    user_entity = await self.fetch_chat_entity(user_id)
                    if not user_entity:
                        continue

                    username = user_entity.username or f"User{user_id}"
                    message += (
                        f"{number_emojis[idx]} <b>@{username}</b> - "
                        f"<b>{user_data['engagement_count']}</b> Points\n"
                    )

                except Exception as e:
                    logger.error(f"Error formatting user {user_id}: {e}")
                    continue

            message += "\n<i>Note: Engagement counts include messages and reactions</i>"

            await self.client.send_message(
                user.id,
                message,
                parse_mode="html",
                buttons=[Button.inline("Back", f"channel_{chat_id}".encode())],
            )

        except Exception as e:
            logger.error(f"Error showing engagement stats: {e}")
            await self.client.send_message(
                user.id,
                "An error occurred while fetching engagement stats.",
                buttons=[Button.inline("Back", f"channel_{chat_id}".encode())],
            )

    async def handle_spam_settings(self, event):
        """Handle spam settings"""
        try:
            callback_data = event.data.decode()
            chat_id = int(callback_data.split("_")[1])  # Get chat_id from second part

            spam_settings = (await self.get_channel_info(chat_id)).get(
                "spam_settings", self.default_spam_settings
            )

            buttons = [
                [
                    Button.inline(
                        f"Max Violations: {spam_settings['max_violations']}",
                        f"spamViolations_{chat_id}".encode(),
                    )
                ],
                [
                    Button.inline(
                        f"Action: {spam_settings['action'].title()}",
                        f"spamAction_{chat_id}".encode(),
                    )
                ],
                [Button.inline("Back", f"back_actions_{chat_id}".encode())],
            ]

            await event.edit("Configure spam detection settings:", buttons=buttons)

        except Exception as e:
            logger.error(f"Error handling spam settings: {e}")

    async def handle_spam_violations(self, event):
        """Handle max violations setting"""
        try:
            callback_data = event.data.decode()
            chat_id = int(callback_data.split("_")[1])  # Get chat_id from second part

            buttons = [
                [
                    Button.inline(
                        f"{i} violations", f"setViolations_{chat_id}_{i}".encode()
                    )
                ]
                for i in [1, 2, 3, 5, 10]
            ]
            buttons.append([Button.inline("Back", f"spamSettings_{chat_id}".encode())])

            await event.edit("Select maximum number of violations:", buttons=buttons)

        except Exception as e:
            logger.error(f"Error handling spam violations: {e}")

    async def handle_spam_action(self, event):
        """Handle spam action setting"""
        try:
            callback_data = event.data.decode()
            chat_id = int(callback_data.split("_")[1])  # Get chat_id from second part

            actions = [
                ("Warn Only", "warn"),
                ("Mute User", "mute"),
                ("Kick User", "kick"),
                ("Ban User", "ban"),
            ]

            buttons = [
                [Button.inline(label, f"setAction_{chat_id}_{action}".encode())]
                for label, action in actions
            ]
            buttons.append([Button.inline("Back", f"spamSettings_{chat_id}".encode())])

            await event.edit("Select action for spam violations:", buttons=buttons)

        except Exception as e:
            logger.error(f"Error handling spam action: {e}")

    async def handle_spam_sensitivity(self, event):
        """Handle spam sensitivity setting"""
        try:
            callback_data = event.data.decode()
            chat_id = int(callback_data.split("_")[1])  # Get chat_id from second part

            sensitivities = ["low", "medium", "high"]
            buttons = [
                [
                    Button.inline(
                        f"{s.title()} Sensitivity",
                        f"setSensitivity_{chat_id}_{s}".encode(),
                    )
                ]
                for s in sensitivities
            ]
            buttons.append([Button.inline("Back", f"spamSettings_{chat_id}".encode())])

            await event.edit("Select spam detection sensitivity:", buttons=buttons)

        except Exception as e:
            logger.error(f"Error handling spam sensitivity: {e}")

    async def update_spam_setting(self, chat_id: int, setting: str, value: any):
        """Update a specific spam setting in the database"""
        try:
            update_query = {f"spam_settings.{setting}": value}

            # Remove await since pymongo is not async
            result = self.channels_collection.update_one(
                {"chat_id": chat_id}, {"$set": update_query}
            )

            # Invalidate cache after update
            self.invalidate_channel_cache(chat_id)
            return result.modified_count > 0

        except Exception as e:
            logger.error(f"Error updating spam setting: {e}")
            return False

    async def handle_spam_toggle(self, event):
        """Toggle spam detection on/off"""
        try:
            callback_data = event.data.decode()
            chat_id = int(callback_data.split("_")[-1])  # Get chat_id from last part

            channel = await self.get_channel_info(chat_id)
            if not channel:
                logger.error(f"No channel found for chat_id: {chat_id}")
                return

            spam_settings = channel.get("spam_settings", self.default_spam_settings)
            current_state = spam_settings.get("enabled", False)

            new_state = not current_state

            await self.update_spam_setting(chat_id, "enabled", new_state)

            if new_state:
                await self.update_spam_setting(chat_id, "max_violations", 3)
                await self.update_spam_setting(chat_id, "action", "mute")
                enabled_message = (
                    "Spam detection enabled (default: mute on 3 violations)."
                )
            else:
                enabled_message = "Spam detection disabled."

            user = await event.get_sender()
            await event.answer(enabled_message, alert=True)

            await self.show_actions(event, chat_id)

        except Exception as e:
            logger.error(f"Error toggling spam detection: {e}")

    async def take_spam_action(
        self, user_id: int, chat_id: int, action: str, spam_message: str = None
    ):
        """Execute the configured action for spam violations"""
        try:
            chat = await self.fetch_chat_entity(chat_id)
            user = await self.fetch_chat_entity(user_id)

            action_message = f"Spam violation action taken: {action}"

            if action == "warn":
                action_message = (
                    f"⚠️ Warning: @{user.username or user_id} has been flagged for spam."
                )
            elif action == "mute":
                action_message = f"⚠️ Warning: @{user.username or user_id} has been flagged for spam and their message was removed."
            elif action == "kick":
                await self.client.kick_participant(chat, user)
                action_message = f"⚠️ Warning: User @{user.username or user_id} has been kicked for spam."
            elif action == "ban":
                await self.client(
                    EditBannedRequest(
                        chat,
                        user,
                        ChatBannedRights(until_date=None, view_messages=True),
                    )
                )
                action_message = f"⚠️ Warning: User @{user.username or user_id} has been banned for spam."

            # Notify admins
            admin_id = await self._find_channel_admin(chat_id)
            if admin_id:
                await self.client.send_message(chat_id, action_message)

                # Send detailed message to admin including the spam content
                admin_message = action_message
                if spam_message:
                    admin_message += f"\n\n📝 **Spam Message:**\n`{spam_message}`"

                await self.safe_send_message(admin_id, admin_message)

        except Exception as e:
            logger.error(f"Error taking spam action: {e}")

    async def schedule_violation_reset(
        self, user_id: int, chat_id: int, delay_seconds: int
    ):
        """Wait for the delay and then reset the user's violation count."""
        await asyncio.sleep(delay_seconds)
        try:
            await self.update_user_violations(user_id, chat_id, 0)
            logger.info(
                f"Reset violation count for user {user_id} in chat {chat_id} after mute expired."
            )
        except Exception as e:
            logger.error(
                f"Error resetting violations for user {user_id} in chat {chat_id}: {e}"
            )

    async def get_user_violations(self, user_id: int, chat_id: int) -> int:
        """Get the number of spam violations for a user in a chat"""
        try:
            result = self.db["spam_violations"].find_one(
                {"user_id": user_id, "chat_id": chat_id}
            )
            return result.get("violations", 0) if result else 0
        except Exception as e:
            logger.error(f"Error getting user violations: {e}")
            return 0

    async def update_user_violations(self, user_id: int, chat_id: int, violations: int):
        """Update the spam violation count for a user in a chat"""
        try:
            self.db["spam_violations"].update_one(
                {"user_id": user_id, "chat_id": chat_id},
                {
                    "$set": {
                        "violations": violations,
                        "last_updated": datetime.now(timezone.utc),
                    }
                },
                upsert=True,
            )
        except Exception as e:
            logger.error(f"Error updating user violations: {e}")

    async def spam_filter_chatgpt(self, message_text: str) -> ChatGPTSpamAnalysis:
        """Use ChatGPT to analyze if text is promotional/spam content."""
        try:
            completion = llm.chat.completions.create(
                model="gpt-4.1-nano-2025-04-14",
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Analyze the message and respond in JSON format with: "
                            "is_ad (boolean), confidence (float 0-1), reason (string), "
                            "and detected_patterns (array of strings)"
                        ),
                    },
                    {"role": "user", "content": message_text},
                ],
                response_format={"type": "json_object"},
            )

            response = json.loads(completion.choices[0].message.content)
            return ChatGPTSpamAnalysis(**response)

        except Exception as e:
            logger.error(f"Error in ChatGPT spam filter: {e}")
            return ChatGPTSpamAnalysis(
                is_ad=False,
                confidence=0.0,
                reason=f"Error in analysis: {str(e)}",
                detected_patterns=[],
            )

    async def flag_suspected_ad(
        self,
        user_id: int,
        chat_id: int,
        message_text: str,
        chatgpt_result: ChatGPTSpamAnalysis,
        spam_analysis: SpamAnalysis,
    ):
        """Flag a message as suspected spam/ad and notify admins."""
        try:
            flagged_data = {
                "user_id": user_id,
                "chat_id": chat_id,
                "message": message_text,
                "detection_time": datetime.now(timezone.utc),
                "chatgpt_analysis": chatgpt_result.model_dump(),
                "spam_analysis": spam_analysis.model_dump(),
            }

            self.db["spam_flags"].insert_one(flagged_data)

            user = await self.fetch_chat_entity(user_id)
        except Exception as e:
            logger.error(f"Error flagging suspected ad: {e}")

    async def _find_channel_admin(self, chat_id: int) -> Optional[int]:
        """Find the primary admin (owner) of a channel."""
        try:
            if chat_id in self.admin_cache and self.admin_cache[chat_id][
                "expiry"
            ] > datetime.now(timezone.utc):
                admin_data = self.admin_cache[chat_id]["data"]
                if isinstance(admin_data, (int, str)):
                    return int(admin_data)

            channel_info = self.channels_collection.find_one({"chat_id": chat_id})
            if channel_info and "admin_id" in channel_info:
                return channel_info["admin_id"]

            return None

        except Exception as e:
            logger.error(f"Error finding channel admin: {e}")
            return None

    async def handle_scheduler_input(self, event):
        try:
            user = await event.get_sender()
            chat_id = self.temp_data[user.id]["chat_id"]
            chat = await self.fetch_chat_entity(chat_id)
            duration_str = event.text.strip()

            if not duration_str.isdigit():
                await event.reply("Please enter a valid number of days.")
                return

            duration_days = int(duration_str)

            # Validate input range (1-30 days)
            if duration_days < 1 or duration_days > 30:
                await event.reply("Please enter a number between 1 and 30 days.")
                return

            inactivity_duration = duration_days * 24 * 3600
            # Set start_time to the future time instead of now
            start_time = datetime.now(timezone.utc) + timedelta(days=duration_days)
            next_removal_time = start_time

            self.channels_collection.update_one(
                {"chat_id": chat_id},
                {
                    "$set": {
                        "inactivity_duration": inactivity_duration,
                        "scheduled_inactive_removal": True,
                        "scheduler_start_time": start_time,
                    }
                },
            )
            self.invalidate_channel_cache(chat_id)

            duration_message = f"{duration_days} days"
            await self.client.send_message(
                user,
                f"Scheduled inactive user removal every {duration_message} for {chat.title}.\n"
                f"Next removal time: {next_removal_time.strftime('%Y-%m-%d %H:%M:%S UTC')}",
                parse_mode="HTML",
                buttons=[[Button.inline("Back", "back".encode())]],
            )
            self.states[user.id] = State.IDLE
            self.temp_data.pop(user.id, None)
        except ValueError as e:
            await self.notify_admin_of_error(
                user.id,
                f"ValueError: {e}",
            )
        except Exception as e:
            logger.error(f"Error handling scheduler input: {e}")

    async def handle_notification_input(self, event):
        try:
            user = await event.get_sender()
            chat_id = self.temp_data[user.id]["chat_id"]
            chat = await self.fetch_chat_entity(chat_id)
            interval_str = event.text.strip()

            if not interval_str.isdigit():
                await event.reply("Please enter a valid number of hours.")
                return

            interval_hours = int(interval_str)

            # Validate input range (1-24 hours)
            if interval_hours < 1 or interval_hours > 24:
                await event.reply("Please enter a number between 1 and 24 hours.")
                return

            interval_seconds = interval_hours * 3600
            start_time = datetime.now(timezone.utc)

            self.channels_collection.update_one(
                {"chat_id": chat_id},
                {
                    "$set": {
                        "notification_interval": interval_seconds,
                        "notification_start_time": start_time,
                    }
                },
            )
            self.invalidate_channel_cache(chat_id)

            await self.client.send_message(
                user,
                f"Engagement notification interval set to {interval_hours} hours for {chat.title}.",
                parse_mode="HTML",
                buttons=[[Button.inline("Back", "back".encode())]],
            )
            self.states[user.id] = State.IDLE
            self.temp_data.pop(user.id, None)
        except Exception as e:
            logger.error(f"Error handling notification input: {e}")

    async def check_bot_permissions(self, chat_id: int) -> Optional[BotPermissions]:
        """Check if bot has required permissions with caching"""
        try:
            # Try cache first
            cached_perms = await self.cache_manager.get_bot_permissions(chat_id)
            if cached_perms:
                return cached_perms

            # Get fresh permissions
            bot_permissions = await self.client.get_permissions(chat_id, "me")

            # Cache the permissions
            perms = BotPermissions(
                can_delete_messages=bot_permissions.delete_messages,
                can_restrict_members=bot_permissions.ban_users,
                can_ban_users=bot_permissions.ban_users,
                is_admin=bot_permissions.is_admin,
            )
            await self.cache_manager.set_bot_permissions(chat_id, perms)

            return perms

        except Exception as e:
            logger.error(f"Error checking bot permissions: {e}")
            return None

    async def handle_top10(self, event):
        try:
            user = await event.get_sender()
            chat = await event.get_chat()
            top_users = await self.get_top_users(chat.id)
            if not top_users:
                msg = "No engagement data available for this channel yet."
                return await self.client.send_message(
                    user.id,
                    msg,
                    buttons=[Button.inline("Back", f"channel_{chat.id}".encode())],
                )

            message = "<b>Top 10 Active Users</b>\n\n"
            number_emojis = [
                "1",
                "2",
                "3",
                "4",
                "5",
                "6",
                "7",
                "8",
                "9",
                "10",
            ]

            for idx, user_data in enumerate(top_users):
                try:
                    user_id = user_data["user_id"]
                    user_entity = await self.fetch_chat_entity(user_id)
                    if not user_entity:
                        continue

                    username = user_entity.username or f"User{user_id}"
                    message += (
                        f"{number_emojis[idx]} <b>@{username}</b> - "
                        f"<b>{user_data['engagement_count']}</b> Points\n"
                    )

                except Exception as e:
                    logger.error(f"Error formatting user {user_id}: {e}")
                    continue

            message += "\n<i>Note: Engagement counts include messages and reactions</i>"

            await self.client.send_message(
                event.chat_id,
                message,
                parse_mode="html",
                buttons=[Button.inline("Back", f"channel_{chat.id}".encode())],
            )

        except Exception as e:
            logger.error(f"Error showing top users: {e}")
            await self.client.send_message(
                event.chat_id,
                "An error occurred while fetching top users.",
                buttons=[Button.inline("Back", f"channel_{chat.id}".encode())],
            )

    async def show_global_messages(self, user, page=1):
        """Show list of global messages with delete options."""
        try:
            if str(user.id) != SUPER_ADMIN_ID:
                return

            page_size = 5
            skip = (page - 1) * page_size

            total_messages = self.global_messages_collection.count_documents({})

            if total_messages == 0:
                await self.client.send_message(
                    user.id,
                    "No global messages found.",
                    buttons=[Button.inline("Back", "back".encode())],
                )
                return

            total_pages = (total_messages + page_size - 1) // page_size

            messages = list(
                self.global_messages_collection.find({})
                .sort("sent_at", pymongo.DESCENDING)
                .skip(skip)
                .limit(page_size)
            )

            message_text = "<b>🌐 Global Messages</b>\n\n"

            buttons = []

            for idx, msg in enumerate(messages, 1):
                sent_time = msg["sent_at"].strftime("%Y-%m-%d %H:%M UTC")
                preview_text = (
                    msg["text"][:50] + "..." if len(msg["text"]) > 50 else msg["text"]
                )
                success_count = msg.get("success_count", 0)
                fail_count = msg.get("fail_count", 0)

                message_text += f"<b>Message #{idx}</b>\n"
                message_text += f"Sent: {sent_time}\n"
                message_text += f"Preview: {preview_text}\n"
                message_text += f"Delivered: {success_count}, Failed: {fail_count}\n"

                if msg.get("has_media"):
                    media_type = msg.get("media_type", "Media")
                    message_text += f"Type: {media_type}\n"

                message_text += "\n"

                # Add delete button to current row if it exists, otherwise create new row
                if buttons and len(buttons[-1]) < 3:  # Max 3 buttons per row
                    buttons[-1].append(
                        Button.inline(
                            f"🗑️ #{idx}",
                            f"deleteGlobalMessage_{user.id}_{msg['message_id']}".encode(),
                        )
                    )
                else:
                    buttons.append(
                        [
                            Button.inline(
                                f"🗑️ #{idx}",
                                f"deleteGlobalMessage_{user.id}_{msg['message_id']}".encode(),
                            )
                        ]
                    )

            nav_buttons = []
            if total_pages > 1:
                if page > 1:
                    nav_buttons.append(
                        Button.inline(
                            f"⬅️ Back",
                            f"globalMessagesPage_{user.id}_{page-1}".encode(),
                        )
                    )
                if page < total_pages:
                    nav_buttons.append(
                        Button.inline(
                            f"➡️ Next",
                            f"globalMessagesPage_{user.id}_{page+1}".encode(),
                        )
                    )

                buttons.append(nav_buttons)
                message_text += f"\nPage {page}/{total_pages}"

            buttons.append([Button.inline("🔙", "back".encode())])

            await self.client.send_message(
                user.id,
                message_text,
                buttons=buttons,
                parse_mode="HTML",
            )

        except Exception as e:
            logger.error(f"Error showing global messages: {e}")
            await self.client.send_message(
                user.id,
                "An error occurred while fetching global messages.",
                buttons=[Button.inline("Back", "back".encode())],
            )

    async def delete_global_message(self, user, message_id):
        """Delete a global message from the database."""
        try:
            if str(user.id) != SUPER_ADMIN_ID:
                return

            message = self.global_messages_collection.find_one(
                {"message_id": message_id}
            )
            if not message:
                await self.client.send_message(
                    user.id,
                    "Message not found. It may have been already deleted.",
                    buttons=[
                        Button.inline("Back to Messages", "viewGlobalMessages".encode())
                    ],
                )
                return

            self.global_messages_collection.delete_one({"message_id": message_id})

            await self.client.send_message(
                user.id,
                "Global message has been deleted successfully.",
                buttons=[
                    Button.inline("Back to Messages", "viewGlobalMessages".encode())
                ],
            )

        except Exception as e:
            logger.error(f"Error deleting global message: {e}")
            await self.client.send_message(
                user.id,
                "An error occurred while deleting the global message.",
                buttons=[Button.inline("Back", "viewGlobalMessages".encode())],
            )

    async def _broadcast_task(self, admin_user_id: int, media, text: Optional[str]):
        """Task to broadcast message to all users with progress updates."""
        progress_message: Optional[types.Message] = None
        try:
            # Fetch only active users
            all_users_cursor = self.info_collection.find(
                {"active": True}, {"admin_id": 1, "_id": 0}
            )
            all_users_list = list(
                all_users_cursor
            )  # Convert cursor to list to get total
            total_users = len(all_users_list)
            success_count = 0
            fail_count = 0

            message_id = str(datetime.now(timezone.utc).timestamp())
            message_data = {
                "message_id": message_id,
                "text": text,
                "has_media": bool(media),
                "sent_at": datetime.now(timezone.utc),
                "success_count": 0,
                "fail_count": 0,
            }
            if media:
                message_data["media_type"] = str(type(media).__name__)
            self.global_messages_collection.insert_one(message_data)

            if total_users == 0:
                await self.safe_send_message(
                    admin_user_id,
                    "No active users found to send the global message to.",
                )
                return

            # Send initial progress message before starting the loop
            progress_message = await self.send_progress_update(
                admin_user_id,
                None,  # No existing message
                0,  # Initial count
                total_users,
                "Global message broadcast",
            )

            progress_interval = max(1, total_users // 20)  # Update e.g. every 5%

            for i, user_doc in enumerate(all_users_list, 1):
                user_id_to_send = user_doc.get("admin_id")
                if not user_id_to_send:
                    fail_count += 1
                    continue
                try:
                    if media:
                        await self.client.send_file(
                            user_id_to_send,
                            file=media,
                            caption=text,
                            parse_mode="HTML",
                        )
                    else:
                        await self.client.send_message(
                            user_id_to_send,
                            text,  # type: ignore
                            parse_mode="HTML",
                        )
                    success_count += 1
                    # Update last_active timestamp on successful send
                    self.info_collection.update_one(
                        {"admin_id": user_id_to_send},
                        {"$set": {"last_active": datetime.now(timezone.utc)}},
                    )
                    await asyncio.sleep(0.1)  # Rate limiting
                except (
                    UserKickedError,
                    UserIsBlockedError,
                    UserRestrictedError,
                ) as e_user_inactive:
                    logger.warning(
                        f"User {user_id_to_send} is inactive ({type(e_user_inactive).__name__}). Marking as inactive."
                    )
                    self.info_collection.update_one(
                        {"admin_id": user_id_to_send},
                        {
                            "$set": {
                                "active": False,
                            }
                        },
                    )
                    fail_count += 1
                except Exception as e_send:
                    error_msg = str(e_send)
                    if "The specified user was deleted" in error_msg:
                        logger.warning(
                            f"User {user_id_to_send} was deleted. Marking as inactive."
                        )
                        self.info_collection.update_one(
                            {"admin_id": user_id_to_send},
                            {
                                "$set": {
                                    "active": False,
                                }
                            },
                        )
                    else:
                        logger.error(
                            f"Failed to send global message to user {user_id_to_send}: {e_send}"
                        )
                    fail_count += 1

                if (i % progress_interval == 0) or (i == total_users):
                    progress_message = await self.send_progress_update(
                        admin_user_id,
                        progress_message,
                        i,
                        total_users,
                        "Global message broadcast",
                    )

            self.global_messages_collection.update_one(
                {"message_id": message_id},
                {"$set": {"success_count": success_count, "fail_count": fail_count}},
            )

            final_summary = f"Global message broadcast completed.\nDelivered: {success_count}\nFailed: {fail_count}"
            # Ensure the final message has the correct buttons
            final_buttons = [
                [Button.inline("View Global Messages", "viewGlobalMessages".encode())],
                [Button.inline("Back", "back".encode())],
            ]
            if progress_message:
                await self.client.edit_message(
                    progress_message, final_summary, buttons=final_buttons
                )
            else:
                await self.safe_send_message(
                    admin_user_id, final_summary, buttons=final_buttons
                )

        except Exception as e_task:
            logger.error(f"Error in _broadcast_task: {e_task}")
            # Ensure error message also has correct buttons
            error_buttons = [[Button.inline("Back", "back".encode())]]
            if progress_message:
                await self.safe_send_message(
                    admin_user_id, f"Broadcast failed: {e_task}", buttons=error_buttons
                )
            else:
                await self.safe_send_message(
                    admin_user_id,
                    f"An error occurred during broadcast: {e_task}",
                    buttons=error_buttons,
                )

    async def process_global_message_content_and_initiate_broadcast(self, event):
        """Handle the global message input, set state to IDLE, and initiate broadcast task."""
        try:
            user = await event.get_sender()
            if str(user.id) != SUPER_ADMIN_ID:
                await event.answer(
                    "This feature is only available to super admin.", alert=True
                )
                return

            media_to_send = event.media
            text_to_send = (
                event.text
                if event.text
                else (event.message.message if event.message and event.media else None)
            )

            # Set state to IDLE immediately
            self.states[user.id] = State.IDLE

            # Send initial confirmation to super admin
            await self.safe_send_message(
                user.id,
                "Global message content received. Initiating broadcast in the background...",
                buttons=[Button.inline("Back to Menu", "back".encode())],
            )

            # Create and start the background task
            asyncio.create_task(
                self._broadcast_task(user.id, media_to_send, text_to_send)
            )

        except Exception as e:
            logger.error(f"Error initiating global message broadcast: {e}")
            self.states[user.id] = State.IDLE  # Ensure state is reset on error too
            await self.safe_send_message(
                user.id,
                "An error occurred while initiating the global message broadcast.",
                buttons=[Button.inline("Back", "back".encode())],
            )


async def main():
    bot = AdminBot(
        API_ID,
        API_HASH,
        BOT_TOKEN,
        MONGO_URI,
        DB_NAME,
        INFO_COLLECTION_NAME,
        CHANNELS_COLLECTION_NAME,
        REMOVED_USERS_COLLECTION_NAME,
        PAYMENT_DETAILS_COLLECTION_NAME,
        ENGAGED_USERS_COLLECTION_NAME,
        IMAGES_COLLECTION_NAME,
        FILTERS_COLLECTION_NAME,
        AD_SPACES_COLLECTION_NAME,
        AD_CLICKS_COLLECTION_NAME,
        GLOBAL_ADSPACES_COLLECTION_NAME,
        DAILY_ENGAGEMENT_COLLECTION,
        GLOBAL_MESSAGES_COLLECTION_NAME,
    )
    try:
        await bot.start()
        bot_task = asyncio.create_task(bot.run())
        scheduler_task = asyncio.create_task(bot.start_scheduler())
        # all_participants = asyncio.create_task(
        #     bot.get_participants_safe("praiseforall")
        # )
        await asyncio.gather(bot_task, scheduler_task)
    except Exception as e:
        logger.critical(f"Critical error in main: {str(e)}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
