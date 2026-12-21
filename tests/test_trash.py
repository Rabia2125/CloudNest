
import pytest
from bson import ObjectId

from blueprints import trash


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
# FAKE DATABASE COLLECTION
# ==========================================

class FakeCollection:

    def __init__(self, documents=None):
        self.documents = documents or []

    def _matches(self, document, query):
        return all(
            document.get(key) == value
            for key, value in query.items()
        )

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


# ==========================================
# FAKE GRIDFS BUCKET
# ==========================================

class FakeGridFSBucket:

    def __init__(self, stored_files=None):
        self.stored_files = stored_files or {}

    def delete(self, file_id):
        if file_id not in self.stored_files:
            raise trash.NoFile("GridFS file not found.")

        del self.stored_files[file_id]


# ==========================================
# FAKE DATABASE
# ==========================================

class FakeDatabase:

    def __init__(self, file_documents=None):
        self.files = FakeCollection(file_documents)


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
def fake_gridfs():
    return FakeGridFSBucket()


# ==========================================
# TEST 1: LOGIN PROTECTION
# ==========================================

def test_trash_requires_login(client):

    response = client.get("/trash/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


# ==========================================
# TEST 2: TRASH PAGE LOADS DELETED FILES
# ==========================================

def test_trash_home_loads_deleted_files(
    logged_in_client,
    monkeypatch
):

    deleted_file = {
        "_id": ObjectId(),
        "user_id": "user123",
        "original_name": "deleted_report.pdf",
        "file_size": 1024,
        "extension": "pdf",
        "gridfs_id": ObjectId(),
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


# ==========================================
# TEST 3: RESTORE FILE SUCCESS
# ==========================================

def test_restore_file_success(
    logged_in_client,
    monkeypatch
):

    file_id = ObjectId()

    deleted_file = {
        "_id": file_id,
        "user_id": "user123",
        "original_name": "restored.pdf",
        "gridfs_id": ObjectId(),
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


# ==========================================
# TEST 4: PERMANENT GRIDFS DELETE
# ==========================================

def test_permanent_delete_success(
    logged_in_client,
    monkeypatch,
    fake_gridfs
):

    file_id = ObjectId()
    gridfs_id = ObjectId()

    fake_gridfs.stored_files[gridfs_id] = {
        "filename": "permanent.pdf",
        "content": b"CloudNest permanent delete test"
    }

    deleted_file = {
        "_id": file_id,
        "user_id": "user123",
        "original_name": "permanent.pdf",
        "gridfs_id": gridfs_id,
        "is_deleted": True
    }

    fake_database = FakeDatabase([deleted_file])

    monkeypatch.setattr(
        trash,
        "get_database",
        lambda: fake_database
    )

    monkeypatch.setattr(
        trash,
        "get_gridfs_bucket",
        lambda database: fake_gridfs
    )

    response = logged_in_client.post(
        f"/trash/permanent-delete/{file_id}"
    )

    assert response.status_code == 302
    assert response.location.endswith("/trash/")

    assert len(fake_database.files.documents) == 0
    assert gridfs_id not in fake_gridfs.stored_files


# ==========================================
# TEST 5: EMPTY TRASH SUCCESS
# ==========================================

def test_empty_trash_success(
    logged_in_client,
    monkeypatch,
    fake_gridfs
):

    first_gridfs_id = ObjectId()
    second_gridfs_id = ObjectId()
    other_gridfs_id = ObjectId()

    fake_gridfs.stored_files.update({
        first_gridfs_id: {
            "filename": "first.pdf",
            "content": b"First file"
        },
        second_gridfs_id: {
            "filename": "second.pdf",
            "content": b"Second file"
        },
        other_gridfs_id: {
            "filename": "other.pdf",
            "content": b"Another user's file"
        }
    })

    deleted_files = [
        {
            "_id": ObjectId(),
            "user_id": "user123",
            "original_name": "first.pdf",
            "gridfs_id": first_gridfs_id,
            "is_deleted": True
        },
        {
            "_id": ObjectId(),
            "user_id": "user123",
            "original_name": "second.pdf",
            "gridfs_id": second_gridfs_id,
            "is_deleted": True
        },
        {
            "_id": ObjectId(),
            "user_id": "another_user",
            "original_name": "other.pdf",
            "gridfs_id": other_gridfs_id,
            "is_deleted": True
        }
    ]

    fake_database = FakeDatabase(deleted_files)

    monkeypatch.setattr(
        trash,
        "get_database",
        lambda: fake_database
    )

    monkeypatch.setattr(
        trash,
        "get_gridfs_bucket",
        lambda database: fake_gridfs
    )

    response = logged_in_client.post("/trash/empty")

    assert response.status_code == 302
    assert response.location.endswith("/trash/")

    # Current user's files must be deleted from GridFS.
    assert first_gridfs_id not in fake_gridfs.stored_files
    assert second_gridfs_id not in fake_gridfs.stored_files

    # Another user's file must remain untouched.
    assert other_gridfs_id in fake_gridfs.stored_files

    assert len(fake_database.files.documents) == 1
    assert (
        fake_database.files.documents[0]["user_id"]
        == "another_user"
    )
