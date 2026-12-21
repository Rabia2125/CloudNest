
from io import BytesIO

import pytest
from bson import ObjectId

from blueprints import files


# ==========================================
# FAKE DATABASE CURSOR
# ==========================================

class FakeCursor:

    def __init__(self, documents):
        self.documents = documents

    def sort(self, field, direction):
        self.documents.sort(
            key=lambda item: item.get(field),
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

        # Preserve an existing GridFS ObjectId.
        if "_id" not in saved_document:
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
            modified_count = 0

        result = Result()

        if document:
            document.update(update.get("$set", {}))
            result.modified_count = 1

        return result


# ==========================================
# FAKE GRIDFS BUCKET
# ==========================================

class FakeGridFSBucket:

    def __init__(self):
        self.stored_files = {}
        self.files_collection = None

    def upload_from_stream(self, filename, source, metadata=None):

        file_id = ObjectId()
        content = source.read()

        self.stored_files[file_id] = {
            "filename": filename,
            "content": content,
            "metadata": metadata or {}
        }

        if self.files_collection is not None:
            self.files_collection.insert_one({
                "_id": file_id,
                "filename": filename,
                "length": len(content),
                "metadata": metadata or {}
            })

        return file_id

    def open_download_stream(self, file_id):

        if file_id not in self.stored_files:
            raise FileNotFoundError("GridFS file not found.")

        return BytesIO(
            self.stored_files[file_id]["content"]
        )

    def delete(self, file_id):

        if file_id not in self.stored_files:
            raise FileNotFoundError("GridFS file not found.")

        del self.stored_files[file_id]


# ==========================================
# FAKE DATABASE
# ==========================================

class FakeDatabase:

    def __init__(self, file_documents=None):

        self.files = FakeCollection(file_documents)
        self.folders = FakeCollection()
        self.gridfs_files = FakeCollection()

    def __getitem__(self, collection_name):

        if collection_name == "cloudnest_files.files":
            return self.gridfs_files

        raise KeyError(collection_name)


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


@pytest.fixture
def fake_gridfs():

    return FakeGridFSBucket()


# ==========================================
# TEST 1: LOGIN PROTECTION
# ==========================================

def test_files_requires_login(client):

    response = client.get("/files/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


# ==========================================
# TEST 2: SUCCESSFUL GRIDFS UPLOAD
# ==========================================

def test_file_upload_success(
    logged_in_client,
    monkeypatch,
    fake_database,
    fake_gridfs
):

    fake_gridfs.files_collection = fake_database.gridfs_files

    monkeypatch.setattr(
        files,
        "get_database",
        lambda: fake_database
    )

    monkeypatch.setattr(
        files,
        "get_gridfs_bucket",
        lambda database: fake_gridfs
    )

    content = b"CloudNest test file content"

    response = logged_in_client.post(
        "/files/upload",
        data={
            "file": (
                BytesIO(content),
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
    assert uploaded_document["file_size"] == len(content)
    assert uploaded_document["is_deleted"] is False

    assert "gridfs_id" in uploaded_document

    gridfs_id = uploaded_document["gridfs_id"]

    assert gridfs_id in fake_gridfs.stored_files

    assert (
        fake_gridfs.stored_files[gridfs_id]["content"]
        == content
    )

    gridfs_metadata = fake_database.gridfs_files.find_one({
        "_id": gridfs_id
    })

    assert gridfs_metadata is not None
    assert gridfs_metadata["length"] == len(content)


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
# TEST 4: SUCCESSFUL GRIDFS DOWNLOAD
# ==========================================

def test_file_download_success(
    logged_in_client,
    monkeypatch,
    fake_gridfs
):

    file_id = ObjectId()
    gridfs_id = ObjectId()

    expected_content = b"CloudNest download test"

    fake_gridfs.stored_files[gridfs_id] = {
        "filename": "test_document.pdf",
        "content": expected_content,
        "metadata": {
            "user_id": "user123"
        }
    }

    fake_database = FakeDatabase([
        {
            "_id": file_id,
            "user_id": "user123",
            "original_name": "test_document.pdf",
            "gridfs_id": gridfs_id,
            "file_size": len(expected_content),
            "content_type": "application/pdf",
            "is_deleted": False
        }
    ])

    monkeypatch.setattr(
        files,
        "get_database",
        lambda: fake_database
    )

    monkeypatch.setattr(
        files,
        "get_gridfs_bucket",
        lambda database: fake_gridfs
    )

    response = logged_in_client.get(
        f"/files/download/{file_id}"
    )

    assert response.status_code == 200
    assert response.data == expected_content

    assert (
        "test_document.pdf"
        in response.headers["Content-Disposition"]
    )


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
