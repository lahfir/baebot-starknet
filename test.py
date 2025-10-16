from telethon import TelegramClient
import os
from dotenv import load_dotenv

load_dotenv()

API_ID = os.getenv("API_ID")
API_HASH = os.getenv("API_HASH")
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Initialize the client
client = TelegramClient("bot", API_ID, API_HASH).start(bot_token=BOT_TOKEN)


async def download_media_by_message(chat_id, message_id):
    try:
        message = await client.get_messages(chat_id, ids=message_id)

        if message and message.media:
            file_path = await client.download_media(
                message.media, file="downloaded_media"
            )
            print(f"File downloaded to: {file_path}")
            return file_path
        else:
            print("No media found in the specified message.")
            return None
    except Exception as e:
        print(f"Error: {e}")
        return None


# Example usage
chat_id = 2080781377  # Replace with the chat ID or username
message_id = 12345  # Replace with the actual message ID that contains the media

with client:
    client.loop.run_until_complete(download_media_by_message(chat_id, message_id))
