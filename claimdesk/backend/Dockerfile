FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY migrations migrations
COPY claimdesk claimdesk

# receipts are saved here, the folder belongs to the app user
RUN useradd app && mkdir receipts && chown app receipts
USER app

HEALTHCHECK --interval=5s --timeout=3s --retries=10 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

# no uvicorn access log: it would print the token in the stream address
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn claimdesk.api.main:create_app --factory --host 0.0.0.0 --port 8000 --no-access-log"]
