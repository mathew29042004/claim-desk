import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from claimdesk.api.errors import add_error_handlers
from claimdesk.api.files import DiskFiles
from claimdesk.api.middleware import add_request_logging
from claimdesk.api.routes import auth, budgets, claims, notifications
from claimdesk.api.stream import Broker
from claimdesk.db.listener import Listener
from claimdesk.db.outbox import OutboxWorker
from claimdesk.domain.notifications import EmailNotifier
from claimdesk.seed import seed_demo
from claimdesk.settings import Settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    state = app.state
    state.listener.start(asyncio.get_running_loop())
    state.delivery.start(state.settings.outbox_seconds)
    yield
    state.delivery.stop()
    state.listener.stop()
    state.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(message)s")

    is_dev = settings.environment == "dev"
    docs_url = "/docs" if is_dev else None
    app = FastAPI(title="ClaimDesk API", docs_url=docs_url, redoc_url=None, lifespan=lifespan)

    database_url = settings.database_url.get_secret_value()
    app.state.settings = settings
    app.state.today = date.today
    app.state.files = DiskFiles(settings.receipts_dir)
    app.state.broker = Broker()
    app.state.engine = create_engine(database_url, pool_pre_ping=True, echo=settings.database_echo)
    app.state.sessions = sessionmaker(app.state.engine)
    app.state.delivery = OutboxWorker(app.state.sessions, EmailNotifier())
    app.state.listener = Listener(database_url, app.state.broker)

    if is_dev:
        with app.state.sessions.begin() as session:
            seed_demo(session, settings.demo_password.get_secret_value())

    add_request_logging(app)
    add_error_handlers(app)
    app.include_router(auth.router)
    app.include_router(claims.router)
    app.include_router(budgets.router)
    app.include_router(notifications.router)

    @app.get("/health", tags=["health"])
    def health():
        return {"status": "ok"}

    return app
