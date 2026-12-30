FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

# Every package, also the ones that others need, with its version and its hash.
COPY requirements.lock .
RUN pip install --no-cache-dir --require-hashes -r requirements.lock && useradd --no-create-home --uid 10001 gastro

COPY alembic.ini main.py ./
COPY migrations migrations
COPY services services
COPY web web
COPY app app

USER gastro
EXPOSE 8000
# Until it answers for the first time it can be changing the tables of the database, as long as update.sh waits.
HEALTHCHECK --interval=15s --timeout=5s --start-period=240s --retries=4 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

# One process: the limits of attempts and of simultaneous generations are kept in memory.
CMD ["sh", "-c", "python -m app.db.migrate && exec uvicorn main:app --host 0.0.0.0 --port 8000 --no-proxy-headers"]
