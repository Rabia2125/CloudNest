
import os
from io import BytesIO
from uuid import uuid4

import pytest
from bson import ObjectId

from blueprints import files


# ==========================================
# FAKE DATABASE COLLECTION
# ==========================================

class FakeCollection:

    def __init__(self, documents=None):
        self.documents = documents or []

    def find(self, query):

        results = [
            document.copy()
            for document in self.documents
            if all(
                document.get(key) == value
                for key, value in query.items()
            )
        ]

        return FakeCursor(results)

    def find_one(self, query):

        for document in self.documents:
            if all(
                document.get(key) == value
                for key, value in query.items()
            ):
                return document

        return None

    def insert_one(self, document):

        saved_document = document.copy()
        saved_document["_id"] = ObjectId()

        self.documents.append(saved_document)

        class Result:
            inserted_id = saved_document["_id"]

        return Result()

    def update_one(self, query, update):

        document = self.find_one(query)

        class Result:
            modified_count = 0

        result = Result()

        if document:
            document.update(update.get("$set", {}))
            result.modified_count = 1

        return result


# ==========================================
# FAKE DATABASE CURSOR
# ==========================================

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


# ==========================================
# FAKE DATABASE
# ==========================================

class FakeDatabase:

    def __init__(self, file_documents=None):
        self.files = FakeCollection(file_documents)
        self.folders = FakeCollection()


# ==========================================
# TEST FIXTURES
# ==========================================

@pytest.fixture
def logged_in_client(client):

    with client.session_transaction() as session:
        session["user_id"] = "user123"
        session["user_name"] = "Test User"
        session["user_email"] = "test@example.com"

    return client


@pytest.fixture
def fake_database():
    return FakeDatabase()


# ==========================================
# TEST 1: LOGIN PROTECTION
# ==========================================

def test_files_requires_login(client):

    response = client.get("/files/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


# ==========================================
# TEST 2: SUCCESSFUL FILE UPLOAD
# ==========================================

def test_file_upload_success(
    logged_in_client,
    monkeypatch,
    fake_database
):

    monkeypatch.setattr(
        files,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post(
        "/files/upload",
        data={
            "file": (
                BytesIO(b"CloudNest test file content"),
                "test_document.pdf"
            )
        },
        content_type="multipart/form-data"
    )

    assert response.status_code == 302
    assert response.location.endswith("/files/")

    assert len(fake_database.files.documents) == 1

    uploaded_document = fake_database.files.documents[0]

    assert uploaded_document["original_name"] == "test_document.pdf"
    assert uploaded_document["extension"] == "pdf"
    assert uploaded_document["file_size"] > 0
    assert uploaded_document["is_deleted"] is False
    assert os.path.isfile(uploaded_document["file_path"])


# ==========================================
# TEST 3: INVALID FILE EXTENSION
# ==========================================

def test_file_upload_invalid_extension(
    logged_in_client,
    monkeypatch,
    fake_database
):

    monkeypatch.setattr(
        files,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post(
        "/files/upload",
        data={
            "file": (
                BytesIO(b"Invalid executable content"),
                "malicious.exe"
            )
        },
        content_type="multipart/form-data"
    )

    assert response.status_code == 302
    assert response.location.endswith("/files/")

    assert len(fake_database.files.documents) == 0


# ==========================================
# TEST 4: SUCCESSFUL FILE DOWNLOAD
# ==========================================

def test_file_download_success(
    logged_in_client,
    monkeypatch,
    tmp_path
):

    file_path = tmp_path / "test_document.pdf"
    file_path.write_bytes(b"CloudNest download test")

    file_id = ObjectId()

    fake_database = FakeDatabase([
        {
            "_id": file_id,
            "user_id": "user123",
            "original_name": "test_document.pdf",
            "file_path": str(file_path),
            "is_deleted": False
        }
    ])

    monkeypatch.setattr(
        files,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.get(
        f"/files/download/{file_id}"
    )

    assert response.status_code == 200
    assert response.data == b"CloudNest download test"
    assert "test_document.pdf" in response.headers["Content-Disposition"]


# ==========================================
# TEST 5: MOVE FILE TO TRASH
# ==========================================

def test_file_delete_success(
    logged_in_client,
    monkeypatch
):

    file_id = ObjectId()

    fake_database = FakeDatabase([
        {
            "_id": file_id,
            "user_id": "user123",
            "original_name": "test_document.pdf",
            "is_deleted": False
        }
    ])

    monkeypatch.setattr(
        files,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.post(
        f"/files/delete/{file_id}"
    )

    assert response.status_code == 302
    assert response.location.endswith("/files/")

    deleted_document = fake_database.files.documents[0]

    assert deleted_document["is_deleted"] is True
    assert "deleted_at" in deleted_document
