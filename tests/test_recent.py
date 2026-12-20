
from datetime import datetime, timezone

import pytest

from blueprints import recent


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


def create_test_file(
    file_id,
    user_id,
    filename,
    is_deleted=False
):
    return {
        "_id": file_id,
        "user_id": user_id,
        "original_name": filename,
        "stored_name": filename,
        "file_path": f"uploads/{filename}",
        "file_size": 1024 * 1024,
        "extension": filename.rsplit(".", 1)[-1],
        "uploaded_at": datetime.now(timezone.utc),
        "is_deleted": is_deleted
    }


def test_recent_files_requires_login(client):
    response = client.get("/recent/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


def test_recent_files_database_unavailable(
    logged_in_client, monkeypatch
):
    monkeypatch.setattr(
        recent,
        "get_database",
        lambda: None
    )

    response = logged_in_client.get("/recent/")

    assert response.status_code == 302
    assert response.location.endswith("/dashboard/")


def test_recent_files_loads_successfully(
    logged_in_client, monkeypatch
):
    file_documents = [
        create_test_file(
            "file1",
            "user123",
            "report.pdf"
        ),
        create_test_file(
            "file2",
            "user123",
            "notes.docx"
        )
    ]

    fake_database = FakeDatabase(file_documents)

    monkeypatch.setattr(
        recent,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.get("/recent/")

    assert response.status_code == 200
    assert b"report.pdf" in response.data
    assert b"notes.docx" in response.data
    assert b"Recent Files" in response.data


def test_recent_files_excludes_deleted_files(
    logged_in_client, monkeypatch
):
    file_documents = [
        create_test_file(
            "file1",
            "user123",
            "active.pdf"
        ),
        create_test_file(
            "file2",
            "user123",
            "deleted.pdf",
            is_deleted=True
        )
    ]

    fake_database = FakeDatabase(file_documents)

    monkeypatch.setattr(
        recent,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.get("/recent/")

    assert response.status_code == 200
    assert b"active.pdf" in response.data
    assert b"deleted.pdf" not in response.data


def test_recent_files_only_shows_current_user_files(
    logged_in_client, monkeypatch
):
    file_documents = [
        create_test_file(
            "file1",
            "user123",
            "my_file.pdf"
        ),
        create_test_file(
            "file2",
            "another_user",
            "other_file.pdf"
        )
    ]

    fake_database = FakeDatabase(file_documents)

    monkeypatch.setattr(
        recent,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.get("/recent/")

    assert response.status_code == 200
    assert b"my_file.pdf" in response.data
    assert b"other_file.pdf" not in response.data
