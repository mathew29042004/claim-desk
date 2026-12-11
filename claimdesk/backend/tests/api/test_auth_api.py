import pytest

from tests.api.conftest import PASSWORD


def test_login_and_me(client):
    response = client.post("/auth/login", json={"email": "divya@example.com", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["role"] == "EMPLOYEE"
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json()["name"] == "Divya Sharma"
    assert me.json()["department"] == "Engineering"


def test_roles_come_back(client, login):
    for name, role in [("arjun", "MANAGER"), ("lakshmi", "FINANCE"), ("priya", "EMPLOYEE")]:
        headers = login(name)
        assert client.get("/auth/me", headers=headers).json()["role"] == role


def test_wrong_password_and_unknown_email_look_the_same(client):
    wrong = client.post("/auth/login", json={"email": "divya@example.com", "password": "nope"})
    unknown = client.post("/auth/login", json={"email": "nobody@example.com", "password": "x"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_account_locks_after_five_wrong_passwords(client):
    for _ in range(5):
        client.post("/auth/login", json={"email": "divya@example.com", "password": "nope"})
    right = client.post("/auth/login", json={"email": "divya@example.com", "password": PASSWORD})
    assert right.status_code == 401


@pytest.mark.parametrize("path", ["/auth/me", "/claims", "/budgets", "/notifications"])
def test_routes_need_a_token(client, path):
    assert client.get(path).status_code == 401


@pytest.mark.parametrize("token", ["junk", "a.b.c"])
def test_bad_tokens(client, token):
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_every_response_has_a_request_id(client):
    assert client.get("/health").headers["X-Request-ID"]
