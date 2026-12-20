
import pytest

from blueprints import dashboard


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

    def count_documents(self, query):

        return sum(
            1 for document in self.documents
            if all(
                document.get(key) == value
                for key, value in query.items()
            )
        )


# ==========================================
# FAKE DATABASE
# ==========================================

class FakeDatabase:

    def __init__(self, files=None, folders=None):
        self.files = FakeCollection(files)
        self.folders = FakeCollection(folders)


# ==========================================
# DASHBOARD FIXTURES
# ==========================================

@pytest.fixture
def dashboard_database():
    return FakeDatabase()


@pytest.fixture
def dashboard_context(monkeypatch):

    captured = {}

    def fake_render_template(template_name, **context):

        captured["template"] = template_name
        captured.update(context)

        return "Dashboard Test Successful"

    monkeypatch.setattr(
        dashboard,
        "render_template",
        fake_render_template
    )

    return captured


@pytest.fixture
def logged_in_client(client):

    with client.session_transaction() as session:

        session["user_id"] = "user123"
        session["user_name"] = "Test User"
        session["user_email"] = "test@example.com"

    return client


# ==========================================
# TEST 1: DASHBOARD LOGIN PROTECTION
# ==========================================

def test_dashboard_requires_login(client):

    response = client.get("/dashboard/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


# ==========================================
# TEST 2: DATABASE UNAVAILABLE
# ==========================================

def test_dashboard_database_unavailable(
    logged_in_client,
    monkeypatch
):

    monkeypatch.setattr(
        dashboard,
        "get_database",
        lambda: None
    )

    response = logged_in_client.get("/dashboard/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


# ==========================================
# TEST 3: DASHBOARD LOAD SUCCESSFULLY
# ==========================================

def test_dashboard_loads_successfully(
    logged_in_client,
    monkeypatch,
    dashboard_database,
    dashboard_context
):

    monkeypatch.setattr(
        dashboard,
        "get_database",
        lambda: dashboard_database
    )

    response = logged_in_client.get("/dashboard/")

    assert response.status_code == 200

    assert response.data == b"Dashboard Test Successful"

    assert dashboard_context["template"] == (
        "dashboard/dashboard.html"
    )

    assert dashboard_context["user_name"] == "Test User"


# ==========================================
# TEST 4: STORAGE CALCULATIONS
# ==========================================

def test_dashboard_storage_calculations(
    logged_in_client,
    monkeypatch,
    dashboard_context
):

    files = [
        {
            "user_id": "user123",
            "is_deleted": False,
            "file_size": 1024 ** 3,
            "uploaded_at": 3
        },
        {
            "user_id": "user123",
            "is_deleted": False,
            "file_size": 2 * 1024 ** 3,
            "uploaded_at": 2
        },
        {
            "user_id": "other_user",
            "is_deleted": False,
            "file_size": 5000,
            "uploaded_at": 1
        },
        {
            "user_id": "user123",
            "is_deleted": True,
            "file_size": 9000,
            "uploaded_at": 0
        }
    ]

    folders = [
        {
            "user_id": "user123",
            "is_deleted": False
        },
        {
            "user_id": "user123",
            "is_deleted": False
        },
        {
            "user_id": "user123",
            "is_deleted": True
        }
    ]

    database = FakeDatabase(files, folders)

    monkeypatch.setattr(
        dashboard,
        "get_database",
        lambda: database
    )

    response = logged_in_client.get("/dashboard/")

    assert response.status_code == 200

    assert dashboard_context["total_files"] == 2

    assert dashboard_context["total_folders"] == 2

    assert dashboard_context["used_bytes"] == (
        3 * 1024 ** 3
    )

    assert dashboard_context["total_bytes"] == (
        5 * 1024 ** 3
    )

    assert dashboard_context["storage_percentage"] == 60.0


# ==========================================
# TEST 5: MAXIMUM FIVE RECENT FILES
# ==========================================

def test_dashboard_shows_maximum_five_recent_files(
    logged_in_client,
    monkeypatch,
    dashboard_context
):

    files = []

    for number in range(8):

        files.append({
            "user_id": "user123",
            "is_deleted": False,
            "file_name": f"file_{number}.pdf",
            "file_size": 1024,
            "uploaded_at": number
        })

    database = FakeDatabase(files=files)

    monkeypatch.setattr(
        dashboard,
        "get_database",
        lambda: database
    )

    response = logged_in_client.get("/dashboard/")

    assert response.status_code == 200

    assert len(
        dashboard_context["recent_files"]
    ) == 5

    assert (
        dashboard_context["recent_files"][0]["file_name"]
        == "file_7.pdf"
    )
