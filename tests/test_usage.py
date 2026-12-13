"""usage のキャッシュとおすすめ判定のテスト。

通信も認証情報の読み取りもしない。キャッシュは一時ディレクトリに置く。
実行: python3 tests/test_usage.py
"""

import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ["XDG_CACHE_HOME"] = tempfile.mkdtemp()
sys.dont_write_bytecode = True

SCRIPT = str(Path(__file__).resolve().parent.parent / "usage")
loader = importlib.machinery.SourceFileLoader("usage_cli", SCRIPT)
usage = importlib.util.module_from_spec(importlib.util.spec_from_loader("usage_cli", loader))
loader.exec_module(usage)

WEEK = 10080


class CacheTest(unittest.TestCase):
    def setUp(self):
        self.now = time.time()
        self.calls = 0
        self.fail = False
        self.reset = int(self.now) + 3600
        self.services = usage.SERVICES
        usage.SERVICES = {"a": ("A", self.fetch)}
        usage.cache_path().unlink(missing_ok=True)

    def tearDown(self):
        usage.SERVICES = self.services

    def fetch(self, timeout):
        self.calls += 1
        if self.fail:
            raise usage.Unavailable("だめ")
        return {"rows": [usage.row("週間", 10, self.reset, WEEK)], "notes": []}

    def run_at(self, ttl, offset):
        """(今回取得した回数, キャッシュを使ったか) を返す。"""
        before = self.calls
        result = usage.gather(["a"], 5, ttl, self.now + offset)[0]
        return self.calls - before, result["cached"]

    def test_reuses_within_ttl_and_refetches_after(self):
        self.assertEqual(self.run_at(300, 0), (1, False))
        self.assertEqual(self.run_at(300, 10), (0, True))
        self.assertEqual(self.run_at(300, 400), (1, False))

    def test_no_cache_refetches_and_still_saves(self):
        self.run_at(300, 0)
        self.assertEqual(self.run_at(0, 10), (1, False))
        self.assertEqual(self.run_at(300, 20), (0, True))

    def test_refetches_once_a_window_has_reset(self):
        self.reset = int(self.now) + 100
        self.run_at(0, 0)
        self.assertEqual(self.run_at(300, 50), (0, True))
        self.assertEqual(self.run_at(300, 101), (1, False))

    def test_failures_are_cached_only_briefly(self):
        self.fail = True
        self.run_at(0, 0)
        self.assertEqual(self.run_at(300, 30), (0, True))
        self.assertEqual(self.run_at(300, 70), (1, False))

    def test_cache_file_is_private(self):
        self.run_at(300, 0)
        self.assertEqual(os.stat(usage.cache_path()).st_mode & 0o777, 0o600)

    def test_malformed_entries_are_not_used(self):
        now = self.now
        for bad in ({"fetched_at": now}, {"fetched_at": now, "rows": []}, {"fetched_at": now, "rows": [{"x": 1}]}, "x", None):
            self.assertFalse(usage.fresh(bad, 300, now), bad)
        self.assertTrue(usage.fresh({"fetched_at": now, "error": "e"}, 300, now))


class JudgeTest(unittest.TestCase):
    def setUp(self):
        self.now = time.time()

    def models(self, services):
        return {m["id"]: m for m in usage.judge_models(services, self.now)}

    def day(self, days=1):
        return int(self.now) + days * 86400

    def test_thresholds(self):
        rows = {"ok": 10, "warn": 75, "crit": 90, "full": 100}
        services = [{"key": k, "name": k, "rows": [usage.row("週間", used, None, WEEK)]} for k, used in rows.items()]
        status = {k: m["status"] for k, m in self.models(services).items()}
        self.assertEqual(status, {"ok": "recommended", "warn": "caution", "crit": "avoid", "full": "avoid"})

    def test_fast_pace_is_caution(self):
        # 週の 1/7 しか経っていないのに 60% 使っている
        services = [{"key": "p", "name": "P", "rows": [usage.row("週間", 60, self.day(6), WEEK)]}]
        self.assertEqual(self.models(services)["p"]["status"], "caution")

    def test_fetch_failure_and_block_are_avoid(self):
        services = [
            {"key": "e", "name": "E", "error": "取れない"},
            {"key": "b", "name": "B", "blocked": "制限中", "rows": [usage.row("週間", 5, self.day(), WEEK)]},
        ]
        models = self.models(services)
        self.assertEqual(models["e"]["status"], "avoid")
        self.assertIn("取れない", models["e"]["reason"])
        self.assertEqual((models["b"]["status"], models["b"]["reason"]), ("avoid", "制限中"))

    def test_base_limit_also_binds_scoped_models(self):
        # 全モデル枠が上限なら、別枠に余裕があるモデルも使えない
        services = [{"key": "c", "name": "C", "base_limits_all": True, "rows": [
            usage.row("5時間（全モデル）", 100, int(self.now) + 600, 300),
            usage.row("週間（X）", 20, self.day(), WEEK, scope="X"),
        ]}]  # fmt: skip
        models = self.models(services)
        self.assertEqual(models["c:x"]["status"], "avoid")
        self.assertEqual(models["c"]["excludes"], ["X"])
        self.assertEqual(models["c"]["name"], "C（X 以外）")

    def test_independent_scopes_do_not_share_limits(self):
        services = [{"key": "g", "name": "G", "rows": [
            usage.row("週間", 95, None, WEEK),
            usage.row("週間（T）", 10, None, WEEK, scope="T"),
        ]}]  # fmt: skip
        models = self.models(services)
        self.assertEqual((models["g"]["status"], models["g:t"]["status"]), ("avoid", "recommended"))

    def test_order_is_status_then_remaining(self):
        services = [
            {"key": "a", "name": "A", "rows": [usage.row("週間", 95, None, WEEK)]},
            {"key": "b", "name": "B", "rows": [usage.row("週間", 40, None, WEEK)]},
            {"key": "c", "name": "C", "rows": [usage.row("週間", 5, None, WEEK)]},
        ]
        self.assertEqual([m["id"] for m in usage.judge_models(services, self.now)], ["c", "b", "a"])


if __name__ == "__main__":
    unittest.main()
