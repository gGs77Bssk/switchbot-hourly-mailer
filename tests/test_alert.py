"""アラート判定の単体テスト."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import main as app
from alert import evaluate, load_active, save_active


def test_boundaries_do_not_alert() -> None:
    assert evaluate(70, 9.0, set()) == ([], set())


def test_each_threshold() -> None:
    msgs, active = evaluate(71, 12.0, set())
    assert len(msgs) == 1 and "相対湿度" in msgs[0] and active == {"rh_high"}
    msgs, active = evaluate(50, 8.99, set())
    assert len(msgs) == 1 and "絶対湿度" in msgs[0] and active == {"ah_low"}


def test_no_repeat_until_cleared() -> None:
    assert evaluate(75, 12, {"rh_high"}) == ([], {"rh_high"})
    assert evaluate(69, 12, {"rh_high"}) == ([], {"rh_high"})
    assert evaluate(68, 12, {"rh_high"}) == ([], set())
    assert evaluate(50, 9.1, {"ah_low"}) == ([], {"ah_low"})
    assert evaluate(50, 9.2, {"ah_low"}) == ([], set())


def test_state_roundtrip(tmp_path: Path) -> None:
    p = tmp_path / "s" / "a.json"
    assert load_active(p) == set()
    save_active(p, {"ah_low"})
    assert load_active(p) == {"ah_low"}
    p.write_text("broken")
    assert load_active(p) == set()


@pytest.fixture
def env(monkeypatch, tmp_path):
    for k in ("SWITCHBOT_TOKEN", "SWITCHBOT_SECRET", "SWITCHBOT_DEVICE_ID",
              "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "MAIL_TO"):
        monkeypatch.setenv(k, "x")
    monkeypatch.setenv("SHEET_WEBHOOK_URL", "")
    monkeypatch.setenv("TEST_ALERT", "")
    monkeypatch.setenv("ALERT_STATE_FILE", str(tmp_path / "a.json"))
    sent = {"mail": []}
    monkeypatch.setattr(app, "get_device_status",
                        lambda *a: {"temperature": 19.0, "humidity": 50})
    monkeypatch.setattr(app, "send_mail", lambda *a: sent["mail"].append(a[3]))
    return sent


def test_main_alerts_once(env) -> None:
    app.main()
    app.main()
    assert sum("湿度アラート" in s for s in env["mail"]) == 1
    assert sum("室温ログ" in s for s in env["mail"]) == 1


def test_test_alert_does_not_touch_state(env, monkeypatch) -> None:
    monkeypatch.setattr(app, "get_device_status",
                        lambda *a: {"temperature": 20.0, "humidity": 60})
    monkeypatch.setenv("TEST_ALERT", "true")
    app.main()
    assert sum("テスト" in s for s in env["mail"]) == 1
    assert load_active(Path(os.environ["ALERT_STATE_FILE"])) == set()


def test_log_hourly_alert_every_run(env, monkeypatch) -> None:
    from datetime import datetime as real

    clock = {}

    class FakeDT:
        @staticmethod
        def now(tz):
            return real(2026, 12, 30, clock["h"], clock["m"], tzinfo=tz)

    monkeypatch.setattr(app, "datetime", FakeDT)
    humidity = {"v": 60}
    monkeypatch.setattr(app, "get_device_status",
                        lambda *a: {"temperature": 20.0, "humidity": humidity["v"]})
    for h, m in [(1, 0), (1, 15), (1, 30), (1, 45), (2, 1), (2, 15)]:
        clock.update(h=h, m=m)
        humidity["v"] = 71 if (h, m) == (1, 30) else 60
        app.main()
    assert sum("室温ログ" in s for s in env["mail"]) == 2
    assert sum("湿度アラート" in s for s in env["mail"]) == 1
