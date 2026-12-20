
from datetime import datetime, timezone

import pytest
from bson import ObjectId

from blueprints import folders


class FakeCollection:
    def __init__(self, documents=None):
        self.documents = documents or []

    def find(self, query):
        results = [
            document.copy()
            for document in self.documents
            if self._matches(document, query)
        ]
        return FakeCursor(results)

    def find_one(self, query):
        for document in self.documents:
            if self._matches(document, query):
                return document
        return None

    def _matches(self, document, query):
        for key, value in query.items():
            actual = document.get(key)

            if isinstance(value, dict):
                if "$ne" in value and actual == value["$ne"]:
                    return False
            elif actual != value:
                return False

        return True

    def insert_one(self, document):
        saved_document = document.copy()
        saved_document["_id"] = ObjectId()
        self.documents.append(saved_document)

        class Result:
            pass

        result = Result()
        result.inserted_id = saved_document["_id"]
        return result

    def update_one(self, query, update):
        document = self.find_one(query)

        class Result:
            matched_count = 0
            modified_count = 0

        result = Result()

        if document is not None:
            result.matched_count = 1

            for key, value in update.get("$set", {}).items():
                document[key] = value

            result.modified_count = 1

        return result

    def update_many(self, query, update):
        matched_count = 0

        for document in self.documents:
            if self._matches(document, query):
                matched_count += 1

                for key in update.get("$unset", {}):
                    document.pop(key, None)

                for key, value in update.get("$set", {}).items():
                    document[key] = value

        class Result:
            pass

        result = Result()
        result.matched_count = matched_count
        result.modified_count = matched_count
        return result

    def count_documents(self, query):
        return sum(
            1 for document in self.documents
            if self._matches(document, query)
        )


class FakeCursor:
    def __init__(self, documents):
        self.documents = documents

    def sort(self, field, direction):
        self.documents.sort(
            key=lambda item: (
                item.get(field) is not None,
                item.get(field)
            ),
            reverse=(direction == -1)
        )
        return self

    def __iter__(self):
        return iter(self.documents)


class FakeDatabase:
    def __init__(self, folder_documents=None, file_documents=None):
        self.folders = FakeCollection(folder_documents)
        self.files = FakeCollection(file_documents)


@pytest.fixture
def logged_in_client(client):
    with client.session_transaction() as session:
        session["user_id"] = "user123"
        session["user_name"] = "Test User"
        session["user_email"] = "test@example.com"

    return client


def test_folders_requires_login(client):
    response = client.get("/folders/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


def test_create_folder_success(
    logged_in_client, monkeypatch
):
    fake_database = FakeDatabase()

    monkeypatch.setattr(
        folders,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post(
        "/folders/create",
        data={"folder_name": "University"}
    )

    assert response.status_code == 302
    assert response.location.endswith("/folders/")
    assert len(fake_database.folders.documents) == 1

    created_folder = fake_database.folders.documents[0]

    assert created_folder["name"] == "University"
    assert created_folder["user_id"] == "user123"
    assert created_folder["is_deleted"] is False
    assert isinstance(created_folder["created_at"], datetime)
    assert isinstance(created_folder["updated_at"], datetime)


def test_create_duplicate_folder(
    logged_in_client, monkeypatch
):
    existing_folder = {
        "_id": ObjectId(),
        "user_id": "user123",
        "name": "University",
        "is_deleted": False
    }

    fake_database = FakeDatabase(
        folder_documents=[existing_folder]
    )

    monkeypatch.setattr(
        folders,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post(
        "/folders/create",
        data={"folder_name": "University"}
    )

    assert response.status_code == 302
    assert response.location.endswith("/folders/")
    assert len(fake_database.folders.documents) == 1


def test_rename_folder_success(
    logged_in_client, monkeypatch
):
    folder_id = ObjectId()

    existing_folder = {
        "_id": folder_id,
        "user_id": "user123",
        "name": "Old Folder",
        "is_deleted": False
    }

    fake_database = FakeDatabase(
        folder_documents=[existing_folder]
    )

    monkeypatch.setattr(
        folders,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post(
        f"/folders/rename/{folder_id}",
        data={"folder_name": "New Folder"}
    )

    assert response.status_code == 302
    assert response.location.endswith("/folders/")
    assert existing_folder["name"] == "New Folder"
    assert isinstance(existing_folder["updated_at"], datetime)


def test_delete_folder_success(
    logged_in_client, monkeypatch
):
    folder_id = ObjectId()

    existing_folder = {
        "_id": folder_id,
        "user_id": "user123",
        "name": "Project Files",
        "is_deleted": False
    }

    existing_file = {
        "_id": ObjectId(),
        "user_id": "user123",
        "folder_id": str(folder_id),
        "original_name": "report.pdf",
        "is_deleted": False
    }

    fake_database = FakeDatabase(
        folder_documents=[existing_folder],
        file_documents=[existing_file]
    )

    monkeypatch.setattr(
        folders,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post(
        f"/folders/delete/{folder_id}"
    )

    assert response.status_code == 302
    assert response.location.endswith("/folders/")

    # Folder should be soft-deleted.
    assert existing_folder["is_deleted"] is True
    assert "deleted_at" in existing_folder

    # File should remain and move to the root level.
    assert existing_file["is_deleted"] is False
    assert "folder_id" not in existing_file
