#!/usr/bin/env python3
"""
Script to disable the scheduler feature for all channels in the database.
This script sets scheduler_start_time to None, scheduled_inactive_removal to False,
and inactivity_duration to None for all documents in the channels collection.
"""

import os
import pymongo
from dotenv import load_dotenv
from datetime import datetime

# Load environment variables
load_dotenv()

# MongoDB connection details
MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = "badactors"
CHANNELS_COLLECTION_NAME = "channels"


def disable_scheduler_for_all_channels():
    """Disables the scheduler feature for all channels in the database."""
    try:
        # Connect to MongoDB
        client = pymongo.MongoClient(MONGO_URI)
        db = client[DB_NAME]
        channels_collection = db[CHANNELS_COLLECTION_NAME]

        # Update all documents in the channels collection
        result = channels_collection.update_many(
            {},  # Empty filter to match all documents
            {
                "$set": {
                    "scheduler_start_time": None,
                    "scheduled_inactive_removal": False,
                    "inactivity_duration": None,
                }
            },
        )

        # Print results
        print(f"=== Scheduler Disable Operation ===")
        print(f"Timestamp: {datetime.now()}")
        print(f"Documents matched: {result.matched_count}")
        print(f"Documents modified: {result.modified_count}")
        print("All scheduler features have been disabled successfully.")

        # Close the connection
        client.close()

        return True
    except Exception as e:
        print(f"Error disabling scheduler: {e}")
        return False


if __name__ == "__main__":
    print("Starting scheduler disable operation...")
    success = disable_scheduler_for_all_channels()

    if success:
        print("Operation completed successfully.")
    else:
        print("Operation failed.")
