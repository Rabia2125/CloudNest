
import pytest

from extensions import bcrypt
from blueprints import auth


@pytest.fixture(autouse=True)
def mock_database(monkeypatch, fake_database):
    monkeypatch.setattr(
        auth,
        "get_database",
        lambda: fake_database
    )


def test_signup_success(client, fake_database):
    response = client.post(
        "/auth/signup",
        data={
            "name": "Test User",
            "email": "test@example.com",
            "password": "Test@1234",
            "confirm_password": "Test@1234"
        }
    )

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")

    assert fake_database.users.count_documents({
        "email": "test@example.com"
    }) == 1


def test_signup_duplicate_email(client, fake_database):
    fake_database.users.insert_one({
        "name": "Existing User",
        "email": "test@example.com",
        "password": "Existing@123"
    })

    response = client.post(
        "/auth/signup",
        data={
            "name": "New User",
            "email": "test@example.com",
            "password": "Test@1234",
            "confirm_password": "Test@1234"
        }
    )

    assert response.status_code == 302

    assert fake_database.users.count_documents({
        "email": "test@example.com"
    }) == 1


def test_signup_weak_password(client, fake_database):
    response = client.post(
        "/auth/signup",
        data={
            "name": "Test User",
            "email": "weak@example.com",
            "password": "weak",
            "confirm_password": "weak"
        }
    )

    assert response.status_code == 302

    assert fake_database.users.count_documents({
        "email": "weak@example.com"
    }) == 0


def test_login_success(client, fake_database):
    hashed_password = bcrypt.generate_password_hash(
        "Test@1234"
    ).decode("utf-8")

    fake_database.users.insert_one({
        "name": "Test User",
        "email": "test@example.com",
        "password": hashed_password
    })

    response = client.post(
        "/auth/login",
        data={
            "email": "test@example.com",
            "password": "Test@1234"
        }
    )

    assert response.status_code == 302
    assert response.location.endswith("/dashboard/")

    with client.session_transaction() as session:
        assert session["user_name"] == "Test User"
        assert session["user_email"] == "test@example.com"
        assert "user_id" in session


def test_login_invalid_password(client, fake_database):
    hashed_password = bcrypt.generate_password_hash(
        "Correct@123"
    ).decode("utf-8")

    fake_database.users.insert_one({
        "name": "Test User",
        "email": "test@example.com",
        "password": hashed_password
    })

    response = client.post(
        "/auth/login",
        data={
            "email": "test@example.com",
            "password": "Wrong@123"
        }
    )

    assert response.status_code == 302
    assert response.location.endswith("/auth/login")

    with client.session_transaction() as session:
        assert "user_id" not in session
