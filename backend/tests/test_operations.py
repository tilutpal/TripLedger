import os
from smtplib import SMTPAuthenticationError
from unittest.mock import MagicMock
from uuid import uuid4

import fakeredis
import pytest
from app import config, mail, worker
from redis import Redis


@pytest.fixture
def queue(monkeypatch):
    # CI supplies a real service. Unique stream names isolate every run.
    server = os.getenv("TRIPLEDGER_TEST_REDIS")
    redis = (
        Redis.from_url(server, decode_responses=True, protocol=2)
        if server
        else fakeredis.FakeRedis(decode_responses=True)
    )
    for label in ("STREAM", "HEARTBEAT", "FAILED"):
        monkeypatch.setattr(worker, label, "test:" + uuid4().hex)
    worker.prepare(redis)
    worker.prepare(redis)
    yield redis
    redis.delete(worker.STREAM, worker.HEARTBEAT, worker.FAILED)


def test_worker_reclaims_abandoned_job(queue, monkeypatch):
    seen = []
    monkeypatch.setattr(worker, "thumbnail", seen.append)
    queue.xadd(worker.STREAM, {"key": "example.jpg"})
    queue.xreadgroup(worker.GROUP, "gone", {worker.STREAM: ">"}, count=1)
    assert worker.process(queue, "replacement", lease=0, wait=100)
    assert seen == ["example.jpg"]
    assert queue.xlen(worker.STREAM) == 0 and queue.get(worker.HEARTBEAT) == "ready"


def test_worker_moves_failed_job_after_three_attempts(queue, monkeypatch):
    def failed(key):
        raise OSError("Simulated read failure")

    monkeypatch.setattr(worker, "thumbnail", failed)
    queue.xadd(worker.STREAM, {"key": "missing.jpg"})
    for _ in range(3):
        assert worker.process(queue, "local", wait=100)
    assert queue.xlen(worker.STREAM) == 0
    assert queue.xrange(worker.FAILED)[0][1] == {"attempts": "3", "key": "missing.jpg"}


def test_public_mode_fails_closed(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC", True)
    with pytest.raises(RuntimeError):
        config.validate_config()
    for name, value in {
        "MAIL_MODE": "smtp",
        "SECURE": True,
        "REDIS": "redis://127.0.0.1",
        "URL": "postgresql+psycopg://localhost/empty",
        "SMTP_HOST": "localhost",
        "SMTP_PASSWORD": uuid4().hex,
        "SMTP_USER": "test",
        "MAIL_FROM": "mail@example.com",
    }.items():
        monkeypatch.setattr(config, name, value)
    with pytest.raises(RuntimeError):
        config.validate_config()
    monkeypatch.setattr(config, "ORIGINS", ["https://example.com"])
    config.validate_config()


def test_mail_uses_tls_before_login_and_keeps_errors_private(monkeypatch, caplog):
    server = MagicMock()
    monkeypatch.setattr(mail.smtplib, "SMTP", server)
    monkeypatch.setattr(config, "MAIL_MODE", "smtp")
    monkeypatch.setattr(config, "MAIL_FROM", "trips@example.com")
    monkeypatch.setattr(config, "SMTP_USER", "sender")
    password, code = uuid4().hex, uuid4().hex
    monkeypatch.setattr(config, "SMTP_PASSWORD", password)
    smtp = server.return_value.__enter__.return_value
    recipient = "traveler@example.com"
    assert mail.deliver(recipient, "verify", code)
    assert [call[0] for call in smtp.method_calls] == [
        "starttls",
        "login",
        "send_message",
    ]
    assert smtp.starttls.call_args.kwargs["context"].check_hostname
    smtp.login.assert_called_once_with("sender", password)
    message = smtp.send_message.call_args.args[0]
    assert message["To"] == recipient and code in message.get_content()
    smtp.login.side_effect = SMTPAuthenticationError(535, password.encode())
    assert not mail.deliver(recipient, "reset", code)
    assert smtp.send_message.call_count == 1
    assert "Mail delivery failed" in caplog.text
    for private in (code, recipient, password):
        assert private not in caplog.text
