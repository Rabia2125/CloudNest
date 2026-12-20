
import os

import pytest
from bson import ObjectId

from blueprints import trash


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


class FakeCollection:
    def __init__(self, documents=None):
        self.documents = documents or []

    def _matches(self, document, query):
        for key, value in query.items():
            if document.get(key) != value:
                return False
        return True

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

    def update_one(self, query, update):
        document = self.find_one(query)

        class Result:
            modified_count = 0

        result = Result()

        if document is not None:
            for key, value in update.get("$set", {}).items():
                document[key] = value

            for key in update.get("$unset", {}):
                document.pop(key, None)

            result.modified_count = 1

        return result

    def delete_one(self, query):
        document = self.find_one(query)

        class Result:
            deleted_count = 0

        result = Result()

        if document is not None:
            self.documents.remove(document)
            result.deleted_count = 1

        return result

    def delete_many(self, query):
        matching_documents = [
            document for document in self.documents
            if self._matches(document, query)
        ]

        for document in matching_documents:
            self.documents.remove(document)

        class Result:
            pass

        result = Result()
        result.deleted_count = len(matching_documents)
        return result


class FakeDatabase:
    def __init__(self, file_documents=None):
        self.files = FakeCollection(file_documents)


@pytest.fixture
def logged_in_client(client):
    with client.session_transaction() as session:
        session["user_id"] = "user123"
        session["user_name"] = "Test User"
        session["user_email"] = "test@example.com"

    return client


def test_trash_requires_login(client):
    response = client.get("/trash/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


def test_trash_home_loads_deleted_files(
    logged_in_client, monkeypatch
):
    deleted_file = {
        "_id": ObjectId(),
        "user_id": "user123",
        "original_name": "deleted_report.pdf",
        "file_size": 1024,
        "extension": "pdf",
        "file_path": "uploads/deleted_report.pdf",
        "is_deleted": True
    }

    fake_database = FakeDatabase([deleted_file])

    monkeypatch.setattr(
        trash,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.get("/trash/")

    assert response.status_code == 200
    assert b"deleted_report.pdf" in response.data


def test_restore_file_success(
    logged_in_client, monkeypatch
):
    file_id = ObjectId()

    deleted_file = {
        "_id": file_id,
        "user_id": "user123",
        "original_name": "restored.pdf",
        "is_deleted": True,
        "deleted_at": "test-date"
    }

    fake_database = FakeDatabase([deleted_file])

    monkeypatch.setattr(
        trash,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post(
        f"/trash/restore/{file_id}"
    )

    assert response.status_code == 302
    assert response.location.endswith("/trash/")
    assert deleted_file["is_deleted"] is False
    assert "deleted_at" not in deleted_file


def test_permanent_delete_success(
    logged_in_client, monkeypatch, tmp_path
):
    file_id = ObjectId()

    file_path = tmp_path / "permanent.pdf"
    file_path.write_bytes(b"CloudNest permanent delete test")

    deleted_file = {
        "_id": file_id,
        "user_id": "user123",
        "original_name": "permanent.pdf",
        "file_path": str(file_path),
        "is_deleted": True
    }

    fake_database = FakeDatabase([deleted_file])

    monkeypatch.setattr(
        trash,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post(
        f"/trash/permanent-delete/{file_id}"
    )

    assert response.status_code == 302
    assert response.location.endswith("/trash/")
    assert len(fake_database.files.documents) == 0
    assert not os.path.exists(file_path)


def test_empty_trash_success(
    logged_in_client, monkeypatch, tmp_path
):
    first_path = tmp_path / "first.pdf"
    second_path = tmp_path / "second.pdf"

    first_path.write_bytes(b"First file")
    second_path.write_bytes(b"Second file")

    deleted_files = [
        {
            "_id": ObjectId(),
            "user_id": "user123",
            "original_name": "first.pdf",
            "file_path": str(first_path),
            "is_deleted": True
        },
        {
            "_id": ObjectId(),
            "user_id": "user123",
            "original_name": "second.pdf",
            "file_path": str(second_path),
            "is_deleted": True
        },
        {
            "_id": ObjectId(),
            "user_id": "another_user",
            "original_name": "other.pdf",
            "file_path": "",
            "is_deleted": True
        }
    ]

    fake_database = FakeDatabase(deleted_files)

    monkeypatch.setattr(
        trash,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post("/trash/empty")

    assert response.status_code == 302
    assert response.location.endswith("/trash/")

    assert not first_path.exists()
    assert not second_path.exists()

    # Another user's file must remain untouched.
    assert len(fake_database.files.documents) == 1
    assert (
        fake_database.files.documents[0]["user_id"]
        == "another_user"
    )
