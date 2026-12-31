"""A Telegram problem must not end a run, repeat a post, or start a cooldown for a post nobody saw."""
import copy
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import main  # noqa: E402
import notify  # noqa: E402
from fetch import SampleProvider  # noqa: E402
from store import Store  # noqa: E402

SGT = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 30, 9, 11, tzinfo=SGT)      # a Wednesday: no digest
CFG = copy.deepcopy(main.load_config(ROOT / "config.yaml"))
CFG["rules"]["target_price"] = 9999                  # makes the main weekend fire a deal alert


class Broken(notify.Notifier):
    def __init__(self, unconfirmed):
        self.unconfirmed, self.tries = unconfirmed, 0

    def guest(self, text):
        self.tries += 1
        raise notify.DeliveryError("Telegram sendMessage failed: timed out", self.unconfirmed)

    admin = guest


class RunSurvives(unittest.TestCase):
    def go(self, unconfirmed):
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        with mock.patch("builtins.print"):
            status = main.run(CFG, store, SampleProvider(ROOT / "samples"), Broken(unconfirmed), NOW, dry_run=True)
        return store, status

    def test_run_finishes_so_the_backup_does_not_search_again(self):
        store, status = self.go(True)
        self.assertEqual(status, "partial")
        self.assertTrue(store.slot_done("morning", NOW.date()))
        self.assertIn("may not have been posted", store.db.execute("SELECT detail FROM runs").fetchone()[0])

    def test_timed_out_alert_counts_as_sent(self):
        self.assertTrue(self.go(True)[0].alerts())

    def test_rejected_alert_does_not_start_the_cooldown(self):
        self.assertFalse(self.go(False)[0].alerts())


class Telegram(unittest.TestCase):
    def send(self, error):
        tg = notify.TelegramNotifier("SECRET", "c", "a")
        with mock.patch("notify.requests.post", side_effect=error) as post, mock.patch("notify.time.sleep"):
            with self.assertRaises(notify.DeliveryError) as cm:
                tg.guest("hi")
        self.assertNotIn("SECRET", str(cm.exception))
        return post.call_count, cm.exception.unconfirmed

    def test_read_timeout_is_never_sent_twice(self):
        self.assertEqual(self.send(requests.ReadTimeout("SECRET")), (1, True))

    def test_connect_timeout_is_retried(self):
        self.assertEqual(self.send(requests.ConnectTimeout("SECRET")), (3, False))


class OldPrices(unittest.TestCase):
    def test_checked_label(self):
        self.assertEqual(notify.checked_label(NOW - timedelta(days=2), NOW), "Mon")
        self.assertEqual(notify.checked_label(NOW - timedelta(days=37), NOW), "23 Nov")

    def test_old_price_gets_no_verdict(self):
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        for days in range(16, 40):
            store.save_pair(NOW - timedelta(days=days), dict(
                pair_id="main:SQ:day", trip="main", airline="SQ", option="day", price=700, out_flight="", out_dep="",
                out_arr="", back_flight="", back_dep="", back_arr="", source="return"))
        self.assertEqual(main.airline_verdict(CFG, store, "SQ", NOW),
                         {"verdict": "TRACKING", "why": "No price found since 14 Dec"})


if __name__ == "__main__":
    unittest.main()
