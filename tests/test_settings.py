
from bson import ObjectId

from blueprints import settings
from extensions import bcrypt


class FakeUsersCollection:
    def __init__(self, users=None):
        self.documents = users or []

    def find_one(self, query):
        for user in self.documents:
            matched = True

            for key, value in query.items():
                if isinstance(value, dict) and "$ne" in value:
                    if user.get(key) == value["$ne"]:
                        matched = False
                        break
                elif user.get(key) != value:
                    matched = False
                    break

            if matched:
                return user.copy()

        return None

    def update_one(self, query, update):
        user = self.find_one(query)

        if user:
            for document in self.documents:
                if document["_id"] == user["_id"]:
                    document.update(update.get("$set", {}))
                    break


class FakeDatabase:
    def __init__(self, users=None):
        self.users = FakeUsersCollection(users)


def create_test_user():
    return {
        "_id": ObjectId(),
        "name": "Test User",
        "email": "test@example.com",
        "password": bcrypt.generate_password_hash(
            "OldPassword123!"
        ).decode("utf-8")
    }


def setup_logged_in_user(client, user):
    with client.session_transaction() as session:
        session["user_id"] = str(user["_id"])
        session["user_name"] = user["name"]
        session["user_email"] = user["email"]


def test_settings_requires_login(client):
    response = client.get("/settings/")

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")


def test_settings_database_unavailable(
    client, monkeypatch
):
    with client.session_transaction() as session:
        session["user_id"] = str(ObjectId())

    monkeypatch.setattr(
        settings,
        "get_database",
        lambda: None
    )

    response = client.get("/settings/")

    assert response.status_code == 302
    assert response.location.endswith("/dashboard/")


def test_settings_page_loads_successfully(
    client, monkeypatch
):
    user = create_test_user()
    database = FakeDatabase([user])

    setup_logged_in_user(client, user)

    monkeypatch.setattr(
        settings,
        "get_database",
        lambda: database
    )

    response = client.get("/settings/")

    assert response.status_code == 200
    assert b"Test User" in response.data


def test_update_profile_successfully(
    client, monkeypatch
):
    user = create_test_user()
    database = FakeDatabase([user])

    setup_logged_in_user(client, user)

    monkeypatch.setattr(
        settings,
        "get_database",
        lambda: database
    )

    response = client.post(
        "/settings/",
        data={
            "action": "update_profile",
            "name": "Updated User",
            "email": "updated@example.com"
        }
    )

    assert response.status_code == 302

    updated_user = database.users.find_one({
        "_id": user["_id"]
    })

    assert updated_user["name"] == "Updated User"
    assert updated_user["email"] == "updated@example.com"

    with client.session_transaction() as session:
        assert session["user_name"] == "Updated User"
        assert session["user_email"] == "updated@example.com"


def test_change_password_successfully(
    client, monkeypatch
):
    user = create_test_user()
    database = FakeDatabase([user])

    setup_logged_in_user(client, user)

    monkeypatch.setattr(
        settings,
        "get_database",
        lambda: database
    )

    response = client.post(
        "/settings/",
        data={
            "action": "change_password",
            "current_password": "OldPassword123!",
            "new_password": "NewPassword456!",
            "confirm_password": "NewPassword456!"
        }
    )

    assert response.status_code == 302

    updated_user = database.users.find_one({
        "_id": user["_id"]
    })

    assert bcrypt.check_password_hash(
        updated_user["password"],
        "NewPassword456!"
    )

    assert not bcrypt.check_password_hash(
        updated_user["password"],
        "OldPassword123!"
    )
