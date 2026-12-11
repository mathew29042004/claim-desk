import asyncio

import pytest

from claimdesk.api.stream import Broker, event_stream
from claimdesk.domain.models import Event

ARJUN, LAKSHMI, FARHAN, DIVYA = 2, 4, 5, 6


def messages(client, headers, query=""):
    return client.get(f"/notifications{query}", headers=headers).json()["items"]


def deliver(app):
    # the background task already ran, this sends anything left in the outbox
    app.state.delivery.send_waiting()


def test_submit_notifies_employee_and_manager(app, client, submitted, divya, arjun, meena):
    submitted()
    deliver(app)
    assert len(messages(client, divya)) == 1
    assert messages(client, arjun)[0]["event"] == "SUBMITTED"
    assert messages(client, meena) == []


def test_unread_come_first(app, client, submitted, divya, arjun):
    claim = submitted()
    client.post(f"/claims/{claim['id']}/approve", headers=arjun)
    deliver(app)
    newest, oldest = messages(client, divya)
    assert newest["event"] == "APPROVED"

    response = client.post(f"/notifications/{newest['id']}/read", headers=divya)
    assert response.json()["read"] is True
    assert [n["id"] for n in messages(client, divya)] == [oldest["id"], newest["id"]]
    assert [n["id"] for n in messages(client, divya, "?unread=true")] == [oldest["id"]]


def test_pages_and_read_all(app, client, submitted, divya):
    for _ in range(3):
        submitted()
    deliver(app)
    first = client.get("/notifications?limit=2", headers=divya).json()
    second = client.get(
        "/notifications", params={"limit": 2, "cursor": first["next_cursor"]}, headers=divya
    ).json()
    assert len({n["id"] for n in first["items"] + second["items"]}) == 3
    assert second["next_cursor"] is None
    assert client.post("/notifications/read-all", headers=divya).json()["count"] == 3
    assert messages(client, divya, "?unread=true") == []


def test_cannot_read_someone_elses(app, client, submitted, divya, arjun):
    submitted()
    deliver(app)
    notification_id = messages(client, arjun)[0]["id"]
    assert client.post(f"/notifications/{notification_id}/read", headers=divya).status_code == 404


def test_actions_queue_the_notifier(client, submitted, arjun, lakshmi, mock_delivery):
    def sent():
        notifications = mock_delivery.send.call_args.args[0]
        return [(n.event, n.recipient_id) for n in notifications]

    claim = submitted("26000", category="TRAVEL")
    assert sent() == [(Event.SUBMITTED, DIVYA), (Event.SUBMITTED, ARJUN)]
    client.post(f"/claims/{claim['id']}/approve", headers=arjun)
    assert sent() == [
        (Event.MANAGER_APPROVED, DIVYA),
        (Event.MANAGER_APPROVED, LAKSHMI),
        (Event.MANAGER_APPROVED, FARHAN),
    ]
    client.post(f"/claims/{claim['id']}/approve", headers=lakshmi)
    client.post(f"/claims/{claim['id']}/pay", headers=lakshmi)
    assert sent() == [(Event.PAID, DIVYA)]


def test_failed_action_queues_nothing(client, arjun, mock_delivery):
    client.post("/claims/999/approve", headers=arjun)
    mock_delivery.send.assert_not_called()


def test_stream_sends_only_your_own():
    async def run():
        broker = Broker()
        events = event_stream(broker, DIVYA, keepalive=5)
        assert await anext(events) == ": connected\n\n"
        broker.publish(ARJUN, {"message": "for Arjun"})
        broker.publish(DIVYA, {"message": "for Divya"})
        text = await anext(events)
        await events.aclose()
        return text, broker

    text, broker = asyncio.run(run())
    assert text.startswith("event: notification")
    assert "for Divya" in text
    assert broker.queues[DIVYA] == []


def test_stream_keeps_the_line_open():
    async def run():
        events = event_stream(Broker(), DIVYA, keepalive=0.01)
        await anext(events)
        text = await anext(events)
        await events.aclose()
        return text

    assert asyncio.run(run()) == ": still here\n\n"


@pytest.mark.parametrize("query", ["", "?access_token=wrong"])
def test_stream_needs_a_token(client, query):
    assert client.get(f"/notifications/stream{query}").status_code == 401
