from datetime import date
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from claimdesk.api.deps import get_delivery
from claimdesk.api.main import create_app
from claimdesk.settings import Settings

PASSWORD = "test-password"
DAY = "2026-06-10"


@pytest.fixture
def settings(urls, clean_db, tmp_path):
    return Settings(
        _env_file=None,
        jwt_secret="t" * 40,
        demo_password=PASSWORD,
        database_url=urls[0],
        receipts_dir=str(tmp_path / "receipts"),
    )


@pytest.fixture
def app(settings):
    app = create_app(settings)
    app.state.today = lambda: date(2026, 6, 15)
    yield app
    app.state.engine.dispose()


@pytest.fixture
def client(app):
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def login(client):
    def do_login(name):
        data = {"email": f"{name}@example.com", "password": PASSWORD}
        token = client.post("/auth/login", json=data).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return do_login


@pytest.fixture
def divya(login):
    return login("divya")


@pytest.fixture
def karthik(login):
    return login("karthik")


@pytest.fixture
def arjun(login):
    return login("arjun")


@pytest.fixture
def meena(login):
    return login("meena")


@pytest.fixture
def lakshmi(login):
    return login("lakshmi")


@pytest.fixture
def farhan(login):
    return login("farhan")


def line(amount="1000", category="OFFICE", description="Keyboard", spent_on=DAY, **extra):
    return {
        "category": category,
        "amount": amount,
        "description": description,
        "spent_on": spent_on,
        **extra,
    }


def pdf(text="bill"):
    return b"%PDF-1.7 " + text.encode()


@pytest.fixture
def create(client, divya):
    def do_create(*lines, title="Office things", headers=None):
        data = {"title": title, "lines": list(lines) or [line()]}
        return client.post("/claims", json=data, headers=headers or divya)

    return do_create


@pytest.fixture
def upload(client, divya):
    def do_upload(claim_id, line_id, data=None, name="bill.pdf", headers=None):
        files = {"file": (name, data or pdf(f"{claim_id}-{line_id}"), "application/pdf")}
        url = f"/claims/{claim_id}/lines/{line_id}/receipt"
        return client.post(url, files=files, headers=headers or divya)

    return do_upload


@pytest.fixture
def submitted(client, divya, create, upload):
    # a claim of Divya with receipts, already submitted
    def do_make(*amounts, category="OFFICE", headers=None):
        headers = headers or divya
        lines = [line(amount, category) for amount in amounts or ["1000"]]
        claim = create(*lines, headers=headers).json()
        for item in claim["lines"]:
            upload(claim["id"], item["id"], headers=headers)
        return client.post(f"/claims/{claim['id']}/submit", headers=headers).json()

    return do_make


@pytest.fixture
def mock_delivery(app):
    delivery = MagicMock(spec=["send"])
    delivery.send = MagicMock()
    app.dependency_overrides[get_delivery] = lambda: delivery
    return delivery
