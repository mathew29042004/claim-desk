import asyncio
import json
from collections.abc import AsyncIterator


class Broker:
    # keeps the open streams of each user and pushes new notifications to them

    def __init__(self):
        self.queues: dict[int, list[asyncio.Queue]] = {}

    def subscribe(self, user_id: int) -> asyncio.Queue:
        queue = asyncio.Queue()
        self.queues.setdefault(user_id, []).append(queue)
        return queue

    def unsubscribe(self, user_id: int, queue: asyncio.Queue) -> None:
        self.queues[user_id].remove(queue)

    def publish(self, user_id: int, data: dict) -> None:
        for queue in self.queues.get(user_id, []):
            queue.put_nowait(data)


async def event_stream(broker: Broker, user_id: int, keepalive: float) -> AsyncIterator[str]:
    queue = broker.subscribe(user_id)
    try:
        yield ": connected\n\n"
        while True:
            try:
                data = await asyncio.wait_for(queue.get(), keepalive)
                yield f"event: notification\ndata: {json.dumps(data)}\n\n"
            except TimeoutError:
                yield ": still here\n\n"
    finally:
        broker.unsubscribe(user_id, queue)
