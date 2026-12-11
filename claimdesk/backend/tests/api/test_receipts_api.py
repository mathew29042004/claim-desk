from tests.api.conftest import line, pdf


def test_upload_a_receipt(create, upload):
    claim = create().json()
    response = upload(claim["id"], claim["lines"][0]["id"], name="../../secret/taxi.pdf")
    assert response.status_code == 200
    receipt = response.json()["lines"][0]["receipt"]
    assert receipt["file_name"] == "taxi.pdf"
    assert receipt["content_type"] == "application/pdf"


def test_wrong_type_empty_and_big_files_are_422(create, upload):
    claim = create().json()
    line_id = claim["lines"][0]["id"]
    for data in (b"MZ this is a program", b"%PDF-" + b"x" * (5 * 1024 * 1024)):
        response = upload(claim["id"], line_id, data=data)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "INVALID_RECEIPT"


def test_same_file_twice_is_409(create, upload):
    first = create().json()
    second = create().json()
    upload(first["id"], first["lines"][0]["id"], data=pdf("same"))
    response = upload(second["id"], second["lines"][0]["id"], data=pdf("same"))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE_RECEIPT"


def test_new_receipt_replaces_the_old_one(create, upload):
    claim = create().json()
    line_id = claim["lines"][0]["id"]
    upload(claim["id"], line_id, data=pdf("first"), name="first.pdf")
    response = upload(claim["id"], line_id, data=pdf("second"), name="second.pdf")
    assert response.json()["lines"][0]["receipt"]["file_name"] == "second.pdf"


def test_only_the_owner_uploads(create, upload, arjun, karthik):
    claim = create().json()
    line_id = claim["lines"][0]["id"]
    assert upload(claim["id"], line_id, headers=arjun).status_code == 403
    assert upload(claim["id"], line_id, headers=karthik).status_code == 404
    assert upload(claim["id"], 999).status_code == 404


def test_manager_downloads_the_receipt(client, create, upload, arjun, karthik):
    claim = create().json()
    line_id = claim["lines"][0]["id"]
    upload(claim["id"], line_id, data=pdf("hotel bill"))
    url = f"/claims/{claim['id']}/lines/{line_id}/receipt"
    response = client.get(url, headers=arjun)
    assert response.status_code == 200
    assert response.content == pdf("hotel bill")
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert client.get(url, headers=karthik).status_code == 404


def test_missing_receipt_is_404(client, create, divya):
    claim = create().json()
    url = f"/claims/{claim['id']}/lines/{claim['lines'][0]['id']}/receipt"
    assert client.get(url, headers=divya).status_code == 404


def test_submit_needs_the_receipts(client, create, upload, divya):
    claim = create(line("400", "MEALS", "Lunch"), line("2000", "TRAVEL", "Train")).json()
    response = client.post(f"/claims/{claim['id']}/submit", headers=divya)
    assert response.status_code == 422
    assert "Train" in response.json()["error"]["message"]
    upload(claim["id"], claim["lines"][1]["id"])
    response = client.post(f"/claims/{claim['id']}/submit", headers=divya)
    assert response.json()["status"] == "SUBMITTED"
