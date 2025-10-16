import firebase_admin
from firebase_admin import credentials, storage
import os
from dotenv import load_dotenv

load_dotenv()

# Path to your Firebase service account JSON file
FIREBASE_CONFIG_PATH = "baebot-fce50-firebase-adminsdk-kwfad-6b1d800322.json"

# Firebase configuration
cred = credentials.Certificate(FIREBASE_CONFIG_PATH)

firebase_admin.initialize_app(
    cred, {"storageBucket": os.getenv("FIREBASE_STORAGE_BUCKET")}
)

bucket = storage.bucket()


async def upload_to_firebase(file_path, file_name):
    blob = bucket.blob(file_name)
    blob.upload_from_filename(file_path)
    blob.make_public()
    return blob.public_url


async def delete_from_firebase(file_name):
    blob = bucket.blob(file_name)
    blob.delete()
