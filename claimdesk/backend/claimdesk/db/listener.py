import asyncio
import json
import logging
import threading

import psycopg
from sqlalchemy.engine import make_url

from claimdesk.api.stream import Broker

logger = logging.getLogger("claimdesk.notifications")


class Listener:
    # listens for postgres NOTIFY and sends it on to the open streams

    def __init__(self, database_url: str, broker: Broker):
        url = make_url(database_url).set(drivername="postgresql")
        self.url = url.render_as_string(hide_password=False)
        self.broker = broker
        self.stopping = threading.Event()
        self.thread = None

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self.thread = threading.Thread(target=self._run, args=(loop,), daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        self.thread.join()

    def _run(self, loop):
        while not self.stopping.is_set():
            try:
                with psycopg.connect(self.url, autocommit=True) as connection:
                    connection.execute("LISTEN new_notification")
                    while not self.stopping.is_set():
                        for message in connection.notifies(timeout=1):
                            self._publish(loop, message.payload)
            except psycopg.OperationalError:
                logger.warning("lost the database connection, trying again")
                self.stopping.wait(2)

    def _publish(self, loop, payload):
        data = json.loads(payload)
        recipient_id = data.pop("recipient_id")
        loop.call_soon_threadsafe(self.broker.publish, recipient_id, data)
