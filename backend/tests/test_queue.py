import fakeredis
import app.runner.queue as q


def test_enqueue_run_uses_queue(monkeypatch):
    fake = fakeredis.FakeStrictRedis()
    monkeypatch.setattr(q, "_connection", lambda: fake)
    job_id = q.enqueue_run(42)
    assert isinstance(job_id, str)
    queued = q.get_queue().get_job_ids()
    assert job_id in queued
