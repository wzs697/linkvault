import os
import sqlite3
import tempfile

os.environ["DB_FILE"] = os.path.join(tempfile.mkdtemp(prefix="linkvault-test-"), "test.db")
os.environ["JWT_SECRET"] = "linkvault-test-secret-change-me-32b!!"

import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def clean_db():
    with sqlite3.connect(main.DB_FILE) as conn:
        conn.execute("DELETE FROM bookmarks")
        conn.execute("DELETE FROM users")


def register(username, password="pw123456"):
    return client.post(
        "/api/auth/register", json={"username": username, "password": password}
    )


def login(username, password="pw123456"):
    return client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_register_returns_jwt_and_hashes_password():
    r = register("alice")
    assert r.status_code == 200
    assert r.json()["token"].count(".") == 2
    with sqlite3.connect(main.DB_FILE) as conn:
        salt, password_hash = conn.execute(
            "SELECT salt, password_hash FROM users WHERE username = ?", ("alice",)
        ).fetchone()
    assert password_hash.startswith("$2")
    assert "pw123456" not in password_hash


def test_register_duplicate_username():
    register("bob")
    assert register("bob").status_code == 400


def test_login_and_wrong_password():
    register("carol")
    ok = login("carol")
    assert ok.status_code == 200
    assert ok.json()["token"].count(".") == 2
    assert login("carol", "wrong").status_code == 401


def test_auth_required_and_tampered_token():
    assert client.get("/api/bookmarks").status_code == 401
    assert client.get("/api/bookmarks", headers=auth("fake-token")).status_code == 401
    token = register("dave").json()["token"]
    tampered = token[:-1] + ("X" if token[-1] != "X" else "Y")
    assert client.get("/api/bookmarks", headers=auth(tampered)).status_code == 401


def test_bookmark_crud():
    token = register("erin").json()["token"]
    created = client.post(
        "/api/bookmarks",
        json={"title": "First", "url": "https://a.com"},
        headers=auth(token),
    )
    assert created.status_code == 200
    bookmark_id = created.json()["id"]

    items = client.get("/api/bookmarks", headers=auth(token)).json()
    assert len(items) == 1 and items[0]["title"] == "First"

    updated = client.put(
        f"/api/bookmarks/{bookmark_id}",
        json={"title": "Updated", "url": "https://b.com"},
        headers=auth(token),
    )
    assert updated.status_code == 200
    items = client.get("/api/bookmarks", headers=auth(token)).json()
    assert items[0]["title"] == "Updated" and items[0]["url"] == "https://b.com"

    deleted = client.delete(f"/api/bookmarks/{bookmark_id}", headers=auth(token))
    assert deleted.status_code == 200 and deleted.json() == {"ok": True}
    assert client.get("/api/bookmarks", headers=auth(token)).json() == []


def test_data_isolation_between_users():
    token_a = register("userA").json()["token"]
    token_b = register("userB").json()["token"]
    bookmark_id = client.post(
        "/api/bookmarks",
        json={"title": "A's", "url": "https://a.com"},
        headers=auth(token_a),
    ).json()["id"]

    assert client.get("/api/bookmarks", headers=auth(token_b)).json() == []
    assert client.put(
        f"/api/bookmarks/{bookmark_id}",
        json={"title": "hacked", "url": "https://x.com"},
        headers=auth(token_b),
    ).status_code == 404
    assert client.delete(
        f"/api/bookmarks/{bookmark_id}", headers=auth(token_b)
    ).status_code == 404
    assert client.put(
        f"/api/bookmarks/{bookmark_id}",
        json={"title": "A2", "url": "https://a2.com"},
        headers=auth(token_a),
    ).status_code == 200
