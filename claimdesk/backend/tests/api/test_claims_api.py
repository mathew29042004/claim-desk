import pytest

from tests.api.conftest import line


def test_create_gives_a_draft(create):
    response = create(line("1200.50"), line("99.50", description="Mouse"))
    assert response.status_code == 201
    claim = response.json()
    assert claim["status"] == "DRAFT"
    assert claim["total"] == "1300.00"
    assert claim["employee_name"] == "Divya Sharma"
    assert [item["receipt"] for item in claim["lines"]] == [None, None]


@pytest.mark.parametrize(
    "lines, code",
    [
        ([line("0")], "INVALID_CLAIM"),
        ([line("10.555")], "INVALID_CLAIM"),
        ([line(description="ab")], "INVALID_CLAIM"),
        ([line("1501", "MEALS")], "POLICY_VIOLATION"),
        ([line(spent_on="2026-06-20")], "POLICY_VIOLATION"),
        ([line(spent_on="2026-01-01")], "POLICY_VIOLATION"),
        ([line(category="FUEL")], "VALIDATION_ERROR"),
        ([line(amount="lots")], "VALIDATION_ERROR"),
    ],
)
def test_bad_claims_are_422(create, lines, code):
    response = create(*lines)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


def test_short_title_is_422(create):
    assert create(line(), title="ab").status_code == 422


def test_who_can_read_a_claim(client, create, divya, karthik, arjun, meena, lakshmi):
    claim_id = create().json()["id"]
    for headers in (divya, arjun, lakshmi):
        assert client.get(f"/claims/{claim_id}", headers=headers).status_code == 200
    # someone else's claim looks missing, so ids can't be guessed
    for headers in (karthik, meena):
        assert client.get(f"/claims/{claim_id}", headers=headers).status_code == 404
    assert client.get("/claims/999", headers=divya).status_code == 404


def test_edit_a_draft(client, create, divya):
    claim = create(line(), line(description="Mouse")).json()
    kept = claim["lines"][0]
    data = {
        "title": "Office things again",
        "lines": [line("1500", id=kept["id"]), line("300", description="Cable")],
        "version": claim["version"],
    }
    response = client.put(f"/claims/{claim['id']}", json=data, headers=divya)
    assert response.status_code == 200
    edited = response.json()
    assert edited["total"] == "1800.00"
    assert edited["lines"][0]["id"] == kept["id"]
    assert len(edited["lines"]) == 2


def test_edit_with_an_old_version_is_409(client, create, divya):
    claim = create().json()
    data = {"title": "New title", "lines": [line()], "version": claim["version"]}
    client.put(f"/claims/{claim['id']}", json=data, headers=divya)
    response = client.put(f"/claims/{claim['id']}", json=data, headers=divya)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "STALE_CLAIM"


def test_only_the_owner_edits(client, create, arjun):
    claim_id = create().json()["id"]
    data = {"title": "Changed by the boss", "lines": [line()]}
    assert client.put(f"/claims/{claim_id}", json=data, headers=arjun).status_code == 403


def test_submitted_claim_cannot_be_edited(client, submitted, divya):
    claim = submitted()
    data = {"title": "Too late", "lines": [line()]}
    response = client.put(f"/claims/{claim['id']}", json=data, headers=divya)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_TRANSITION"


def test_lists_mine_team_and_finance(client, create, submitted, divya, arjun, lakshmi, karthik):
    create()
    submitted()
    create(headers=karthik)

    mine = client.get("/claims", headers=divya).json()["items"]
    assert len(mine) == 2

    team = client.get("/claims?view=team&status=SUBMITTED", headers=arjun).json()["items"]
    assert [item["status"] for item in team] == ["SUBMITTED"]
    assert len(client.get("/claims?view=team", headers=arjun).json()["items"]) == 3

    everything = client.get("/claims?view=finance", headers=lakshmi).json()["items"]
    assert len(everything) == 3


def test_views_are_checked(client, divya, arjun):
    assert client.get("/claims?view=team", headers=divya).status_code == 403
    assert client.get("/claims?view=finance", headers=arjun).status_code == 403
    assert client.get("/claims?view=everyone", headers=divya).status_code == 422


def test_list_pages(client, create, divya):
    for number in range(5):
        create(title=f"Claim {number}")
    first = client.get("/claims?limit=2", headers=divya).json()
    second = client.get(
        "/claims", params={"limit": 2, "cursor": first["next_cursor"]}, headers=divya
    ).json()
    third = client.get(
        "/claims", params={"limit": 2, "cursor": second["next_cursor"]}, headers=divya
    ).json()
    titles = [item["title"] for item in first["items"] + second["items"] + third["items"]]
    assert titles == ["Claim 4", "Claim 3", "Claim 2", "Claim 1", "Claim 0"]
    assert third["next_cursor"] is None


def test_broken_json_and_cursor_are_400(client, divya):
    response = client.post(
        "/claims", content="{oops", headers={**divya, "Content-Type": "application/json"}
    )
    assert response.status_code == 400
    assert client.get("/claims?cursor=nonsense", headers=divya).status_code == 400


def test_huge_numbers_and_nul_characters_are_refused(create):
    assert create(line("99999999999999999999")).status_code == 422
    assert create(line(), title="Bad \x00 title").status_code == 422


def test_search_by_title(client, create, divya, lakshmi):
    create(line(), title="Client visit Mumbai")
    create(line(), title="Team lunch Chennai")
    create(line(), title="100% cotton shirts")

    def titles(url, headers):
        return [item["title"] for item in client.get(url, headers=headers).json()["items"]]

    assert titles("/claims?q=mumbai", divya) == ["Client visit Mumbai"]
    assert titles("/claims?view=finance&q=  CHENNAI ", lakshmi) == ["Team lunch Chennai"]
    # % is a normal character here, not "match anything"
    assert titles("/claims?q=%25", divya) == ["100% cotton shirts"]
    assert titles("/claims?q=pune", divya) == []
