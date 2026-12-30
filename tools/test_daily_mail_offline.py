"""Offline regression for the mailbox opt-in in the daily task plan."""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["CSP_NO_TASK_LOG"] = "1"

from sc import config  # noqa: E402
from tasks import daily, runner  # noqa: E402


class FakeCtx:
    def __init__(self, g):
        self.g = g

    def get_game(self):
        return self.g


def plan(mail):
    p = {"launch": False, "auto": True, "gift": False, "reward": False,
         "hotel": False, "end": False,
         "auto_sub": {"mail": mail, "stamina": False, "vine": False, "coffee": False}}
    return p


def main():
    assert config.DEFAULTS["steps"]["signin"] is False
    assert config.DEFAULTS["steps"]["fourteen"] is False
    assert config.DAILY_DEFAULTS["auto_sub"]["mail"] is False
    assert runner.enabled_items(plan(False)) == []
    assert runner.enabled_items(plan(True)) == ["mail"]
    assert runner.ITEM_TITLES["mail"] == "领取邮件"
    assert "邮箱" in runner.expected_text("mail", plan(True))
    # Legacy fixtures with no 'mail' key remain off; the parent still gates it.
    legacy = plan(True)
    legacy["auto_sub"].pop("mail")
    assert runner.enabled_items(legacy) == []
    legacy["auto_sub"]["mail"] = True
    legacy["auto"] = False
    assert runner.enabled_items(legacy) == []

    orig = daily.claim_mail
    try:
        g = object()
        daily.claim_mail = lambda a, dry: {"opened": True, "clicks": 2}
        r = runner.DailyRunner(FakeCtx(g), plan(True))
        r._ensure_world = lambda *a, **k: True
        r._run_mail()
        assert r.results[-1]["status"] == "ok" and "2 次" in r.results[-1]["actual"]
        daily.claim_mail = lambda a, dry: {"opened": True, "clicks": 0}
        r._run_mail()
        assert r.results[-1]["status"] == "skip"
        daily.claim_mail = lambda a, dry: {"opened": False, "clicks": 0}
        r._run_mail()
        assert r.results[-1]["status"] == "fail"
        daily.claim_mail = lambda a, dry: (_ for _ in ()).throw(RuntimeError("boom"))
        r._run_mail()
        assert r.results[-1]["status"] == "fail"
        # Dry run and missing game never call the executor.
        called = []
        daily.claim_mail = lambda a, dry: called.append(dry)
        rd = runner.DailyRunner(FakeCtx(g), plan(True), dry=True)
        rd._run_mail()
        assert rd.results[-1]["status"] == "planned" and not called
        rn = runner.DailyRunner(FakeCtx(None), plan(True))
        rn._run_mail()
        assert rn.results[-1]["status"] == "fail" and not called
    finally:
        daily.claim_mail = orig

    print("DAILY_MAIL_OFFLINE_OK")


if __name__ == "__main__":
    main()
