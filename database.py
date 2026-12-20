
import os
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")
DATABASE_NAME = os.getenv("DATABASE_NAME", "cloudnest_db")

client = None
database = None


def connect_database():
    global client, database

    try:
        if not MONGO_URI:
            raise ValueError("MONGO_URI is missing in .env file")

        client = MongoClient(
            MONGO_URI,
            serverSelectionTimeoutMS=10000
        )

        # Test MongoDB connection
        client.admin.command("ping")

        # Select CloudNest database
        database = client[DATABASE_NAME]

        # Create users collection if it does not exist
        if "users" not in database.list_collection_names():
            database.create_collection("users")

        print("================================")
        print("MongoDB Connected Successfully!")
        print(f"Database Name: {DATABASE_NAME}")
        print("Users Collection Ready!")
        print("================================")

        return database

    except (PyMongoError, ValueError) as error:
        print("MongoDB Connection Failed!")
        print(f"Error: {error}")

        if client:
            client.close()

        client = None
        database = None

        return None


def get_database():
    return database


def close_database():
    global client, database

    if client:
        client.close()

    client = None
    database = None
