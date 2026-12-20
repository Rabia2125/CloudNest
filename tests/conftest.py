
import sys
from pathlib import Path
import tempfile
from uuid import uuid4

import pytest

# Add CloudNest project root to Python import path
PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import app as flask_app


class FakeCollection:

    def __init__(self):
        self.documents = []

    def find_one(self, query):
        for document in self.documents:
            if all(
                document.get(key) == value
                for key, value in query.items()
            ):
                return document
        return None

    def insert_one(self, document):
        document = document.copy()
        document["_id"] = str(uuid4())
        self.documents.append(document)

        class Result:
            pass

        result = Result()
        result.inserted_id = document["_id"]

        return result

    def update_one(self, query, update):
        document = self.find_one(query)

        if document:
            document.update(update.get("$set", {}))

    def count_documents(self, query):
        return sum(
            1 for document in self.documents
            if all(
                document.get(key) == value
                for key, value in query.items()
            )
        )


class FakeDatabase:

    def __init__(self):
        self.users = FakeCollection()
        self.name = "cloudnest_test_db"

    def list_collection_names(self):
        return ["users"]


@pytest.fixture
def fake_database():
    return FakeDatabase()


@pytest.fixture
def client():

    flask_app.config.update(
        TESTING=True,
        SECRET_KEY="cloudnest-testing-secret",
        WTF_CSRF_ENABLED=False
    )

    with tempfile.TemporaryDirectory() as temp_folder:

        flask_app.config["UPLOAD_FOLDER"] = temp_folder

        with flask_app.test_client() as test_client:
            yield test_client
