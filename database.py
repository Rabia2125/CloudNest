
import os

from pymongo import MongoClient
from pymongo.errors import PyMongoError
from dotenv import load_dotenv

load_dotenv()

DATABASE_NAME = os.getenv("DATABASE_NAME", "cloudnest_db")

client = None
database = None


def connect_database():
    global client, database

    try:
        mongo_uri = os.getenv("MONGO_URI")

        if not mongo_uri:
            raise ValueError("MONGO_URI environment variable is missing.")

        # Reuse an existing connection if available.
        if client is not None and database is not None:
            client.admin.command("ping")
            return database

        client = MongoClient(
            mongo_uri,
            serverSelectionTimeoutMS=10000,
            connectTimeoutMS=10000
        )

        # Verify MongoDB connection.
        client.admin.command("ping")

        # Select CloudNest database.
        database = client[DATABASE_NAME]

        # Ensure users collection exists.
        if "users" not in database.list_collection_names():
            database.create_collection("users")

        print("================================")
        print("MongoDB Connected Successfully!")
        print(f"Database Name: {database.name}")
        print("Users Collection Ready!")
        print("================================")

        return database

    except (PyMongoError, ValueError) as error:
        print("MongoDB Connection Failed!")
        print(f"Error: {error}")

        if client is not None:
            client.close()

        client = None
        database = None

        return None


def get_database():
    global database

    # Automatically connect when the database is first requested.
    if database is None:
        return connect_database()

    return database


def close_database():
    global client, database

    if client is not None:
        client.close()

    client = None
    database = None
