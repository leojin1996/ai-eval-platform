"""RQ worker entrypoint: `python worker.py`. Creates the SQLite schema, then consumes the queue."""
from redis import Redis
from rq import Worker, Queue
from app.config import get_settings
from app.api.deps import init_db

if __name__ == "__main__":
    init_db()
    conn = Redis.from_url(get_settings().redis_url)
    Worker([Queue("evals", connection=conn)], connection=conn).work()
