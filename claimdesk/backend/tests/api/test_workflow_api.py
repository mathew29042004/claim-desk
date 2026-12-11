from tests.api.conftest import line


def act(client, claim, action, headers, **body):
    return client.post(f"/claims/{claim['id']}/{action}", json=body or None, headers=headers)


def budget_used(client, headers, department="Engineering"):
    for budget in client.get("/budgets", headers=headers).json():
        if budget["department"] == department:
            return budget["used"]


def test_small_claim_approved_by_the_manager(client, submitted, arjun, lakshmi):
    claim = submitted("4000")
    response = act(client, claim, "approve", arjun)
    assert response.status_code == 200
    assert response.json()["status"] == "APPROVED"
    assert budget_used(client, lakshmi) == "4000.00"


def test_big_claim_goes_to_finance(client, submitted, arjun, lakshmi):
    claim = submitted("25000.01", category="TRAVEL")
    assert claim["needs_finance"] is True
    assert act(client, claim, "approve", arjun).json()["status"] == "MANAGER_APPROVED"
    assert budget_used(client, lakshmi) == "0.00"

    queue = client.get("/claims?view=finance&status=MANAGER_APPROVED", headers=lakshmi).json()
    assert [item["id"] for item in queue["items"]] == [claim["id"]]
    assert act(client, claim, "approve", lakshmi).json()["status"] == "APPROVED"
    assert budget_used(client, lakshmi) == "25000.01"


def test_only_the_right_people_decide(client, submitted, karthik, meena, lakshmi, arjun):
    claim = submitted("26000", category="TRAVEL")
    assert act(client, claim, "approve", karthik).status_code == 404
    assert act(client, claim, "approve", meena).status_code == 404
    assert act(client, claim, "approve", lakshmi).status_code == 403
    act(client, claim, "approve", arjun)
    assert act(client, claim, "approve", arjun).status_code == 403


def test_return_then_submit_again(client, submitted, divya, arjun):
    claim = submitted()
    response = act(client, claim, "return", arjun, note="Add the shop name")
    assert response.json()["status"] == "RETURNED"
    assert response.json()["note"] == "Add the shop name"

    lines = [line(id=claim["lines"][0]["id"], description="Keyboard from Croma")]
    client.put(f"/claims/{claim['id']}", json={"title": "Office", "lines": lines}, headers=divya)
    again = act(client, claim, "submit", divya).json()
    assert again["status"] == "SUBMITTED"
    assert again["note"] is None


def test_reject_needs_a_note(client, submitted, arjun):
    claim = submitted()
    assert act(client, claim, "reject", arjun).status_code == 422
    blank = act(client, claim, "reject", arjun, note="   ")
    assert blank.json()["error"]["code"] == "INVALID_CLAIM"
    assert act(client, claim, "reject", arjun, note="Personal").json()["status"] == "REJECTED"


def test_decide_twice_is_409(client, submitted, arjun):
    claim = submitted()
    act(client, claim, "approve", arjun)
    response = act(client, claim, "reject", arjun, note="Changed my mind")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_TRANSITION"


def test_approve_with_an_old_version_is_409(client, submitted, arjun, divya):
    claim = submitted()
    response = act(client, claim, "approve", arjun, version=claim["version"] - 1)
    assert response.json()["error"]["code"] == "STALE_CLAIM"


def test_finance_approval_over_the_budget_is_409(client, submitted, arjun, lakshmi):
    claims = [submitted("30000", "30000", category="TRAVEL") for _ in range(4)]
    for claim in claims:
        act(client, claim, "approve", arjun)
    for claim in claims[:3]:
        act(client, claim, "approve", lakshmi)
    response = act(client, claims[3], "approve", lakshmi)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert "₹20,000.00" in response.json()["error"]["message"]


def test_pay_is_idempotent(client, submitted, arjun, lakshmi):
    claim = submitted()
    act(client, claim, "approve", arjun)
    key = {**lakshmi, "Idempotency-Key": "pay-1"}
    first = client.post(f"/claims/{claim['id']}/pay", headers=key)
    second = client.post(f"/claims/{claim['id']}/pay", headers=key)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert first.json()["status"] == "PAID"
    # without the key it is a new payment, and the claim is already paid
    again = client.post(f"/claims/{claim['id']}/pay", headers=lakshmi)
    assert again.status_code == 409


def test_pay_only_approved_claims_and_only_finance(client, submitted, arjun, lakshmi):
    claim = submitted()
    assert client.post(f"/claims/{claim['id']}/pay", headers=lakshmi).status_code == 409
    act(client, claim, "approve", arjun)
    assert client.post(f"/claims/{claim['id']}/pay", headers=arjun).status_code == 403


def test_payments_queue(client, submitted, arjun, lakshmi):
    claim = submitted()
    act(client, claim, "approve", arjun)
    to_pay = client.get("/claims?view=finance&status=APPROVED", headers=lakshmi).json()["items"]
    assert [item["id"] for item in to_pay] == [claim["id"]]
    client.post(f"/claims/{claim['id']}/pay", headers=lakshmi)
    paid = client.get("/claims?view=finance&status=PAID", headers=lakshmi).json()["items"]
    assert [item["id"] for item in paid] == [claim["id"]]


def test_finance_does_not_see_own_claims_in_the_queue(client, submitted, lakshmi, farhan, login):
    suresh = login("suresh")
    claim = submitted("26000", category="TRAVEL", headers=lakshmi)
    act(client, claim, "approve", suresh)
    mine = client.get("/claims?view=finance", headers=lakshmi).json()["items"]
    assert mine == []
    theirs = client.get("/claims?view=finance", headers=farhan).json()["items"]
    assert [item["id"] for item in theirs] == [claim["id"]]
    assert act(client, claim, "approve", lakshmi).status_code == 403


def test_budgets(client, lakshmi, divya):
    budgets = client.get("/budgets?month=2026-06", headers=lakshmi).json()
    assert [b["department"] for b in budgets] == ["Engineering", "Finance", "Management", "Sales"]
    assert budgets[0]["remaining"] == "200000.00"
    assert client.get("/budgets", headers=divya).status_code == 403
    assert client.get("/budgets?month=2026-13", headers=lakshmi).status_code == 422


def test_manager_without_a_manager_cannot_submit(client, create, login):
    suresh = login("suresh")
    claim = create(line("100", "MEALS", "Tea"), headers=suresh).json()
    response = client.post(f"/claims/{claim['id']}/submit", headers=suresh)
    assert response.status_code == 422


def test_history_shows_who_did_what(client, submitted, divya, arjun, lakshmi, karthik):
    claim = submitted("26000", category="TRAVEL")
    act(client, claim, "approve", arjun)
    act(client, claim, "return", lakshmi, note="Add the boarding pass")
    history = client.get(f"/claims/{claim['id']}/history", headers=divya).json()
    assert [(step["action"], step["actor_name"]) for step in history] == [
        ("CREATED", "Divya Sharma"),
        ("SUBMITTED", "Divya Sharma"),
        ("MANAGER_APPROVED", "Arjun Rao"),
        ("RETURNED", "Lakshmi Iyer"),
    ]
    assert history[-1]["note"] == "Add the boarding pass"
    # same rule as the claim itself
    assert client.get(f"/claims/{claim['id']}/history", headers=karthik).status_code == 404
