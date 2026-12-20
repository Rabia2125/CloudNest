
import pytest

from blueprints import storage


class FakeCursor:
    def __init__(self, documents):
        self.documents = documents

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


def test_storage_requires_login(client):
    response = client.get("/storage/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


def test_storage_database_unavailable(
    logged_in_client, monkeypatch
):
    monkeypatch.setattr(
        storage,
        "get_database",
        lambda: None
    )

    response = logged_in_client.get("/storage/")

    assert response.status_code == 302
    assert response.location.endswith("/dashboard/")


def test_storage_page_loads_successfully(
    logged_in_client, monkeypatch
):
    file_documents = [
        {
            "_id": "file1",
            "user_id": "user123",
            "original_name": "report.pdf",
            "extension": "pdf",
            "file_size": 1024 * 1024,
            "is_deleted": False
        },
        {
            "_id": "file2",
            "user_id": "user123",
            "original_name": "photo.jpg",
            "extension": "jpg",
            "file_size": 2 * 1024 * 1024,
            "is_deleted": False
        }
    ]

    fake_database = FakeDatabase(file_documents)

    monkeypatch.setattr(
        storage,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.get("/storage/")

    assert response.status_code == 200
    assert b"Storage" in response.data


def test_storage_calculations(
    logged_in_client, monkeypatch
):
    file_documents = [
        {
            "_id": "file1",
            "user_id": "user123",
            "original_name": "document.pdf",
            "extension": "pdf",
            "file_size": 1024 ** 3,
            "is_deleted": False
        },
        {
            "_id": "file2",
            "user_id": "user123",
            "original_name": "photo.jpg",
            "extension": "jpg",
            "file_size": 2 * 1024 ** 3,
            "is_deleted": False
        }
    ]

    fake_database = FakeDatabase(file_documents)

    monkeypatch.setattr(
        storage,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.get("/storage/")

    assert response.status_code == 200

    # 3 GB used out of 5 GB = 60%.
    assert b"3.000 GB" in response.data
    assert b"2.000 GB" in response.data
    assert b"60.0" in response.data or b"60" in response.data


def test_storage_file_categories(
    logged_in_client, monkeypatch
):
    file_documents = [
        {
            "_id": "file1",
            "user_id": "user123",
            "original_name": "report.pdf",
            "extension": "pdf",
            "file_size": 1024 * 1024,
            "is_deleted": False
        },
        {
            "_id": "file2",
            "user_id": "user123",
            "original_name": "photo.png",
            "extension": "png",
            "file_size": 2 * 1024 * 1024,
            "is_deleted": False
        },
        {
            "_id": "file3",
            "user_id": "user123",
            "original_name": "data.xlsx",
            "extension": "xlsx",
            "file_size": 3 * 1024 * 1024,
            "is_deleted": False
        },
        {
            "_id": "file4",
            "user_id": "user123",
            "original_name": "archive.zip",
            "extension": "zip",
            "file_size": 4 * 1024 * 1024,
            "is_deleted": False
        }
    ]

    fake_database = FakeDatabase(file_documents)

    monkeypatch.setattr(
        storage,
        "get_database",
        lambda: fake_database
    )

    response = logged_in_client.get("/storage/")

    assert response.status_code == 200

    # Verify category names are rendered.
    assert b"Images" in response.data
    assert b"Documents" in response.data
    assert b"Spreadsheets" in response.data
    assert b"Archives" in response.data

    # Total file count should be four.
    assert b"4" in response.data
