"""Keeps the report page to the rules in DESIGN.md."""
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import design  # noqa: E402
import main  # noqa: E402
import report  # noqa: E402
from store import Store  # noqa: E402

SGT = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 30, 9, 11, tzinfo=SGT)
CFG = main.load_config(ROOT / "config.yaml")


def contrast(a: str, b: str) -> float:
    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def quote(store, pair_id, price, ts):
    trip, airline, option = pair_id.split(":")
    store.save_pair(ts, dict(pair_id=pair_id, trip=trip, airline=airline, option=option, price=price,
                             out_flight="X", out_dep="09:15", out_arr="12:00", back_flight="Y", back_dep="20:00",
                             back_arr="22:40", source="return", url="https://example.com/?a=1&b=2"))


def page(*quotes) -> str:
    folder = Path(tempfile.mkdtemp())
    store = Store(folder / "t.db")
    for q in quotes:
        quote(store, *q)
    report.build(store, CFG, folder / "r.html", NOW)
    return (folder / "r.html").read_text()


class Tokens(unittest.TestCase):
    def test_text_contrast(self):
        for mode in (design.LIGHT, design.DARK):
            for fg, bg in (("text", "surface"), ("text-2", "surface"), ("text", "idle"), ("accent", "surface"),
                           ("on-accent", "accent"), ("on-band", "band")):
                with self.subTest(fg=fg, bg=bg, mode=mode):
                    self.assertGreaterEqual(contrast(design.color(fg, mode), design.color(bg, mode)), 4.5)

    def test_airline_colours_stand_out(self):
        for mode in (design.LIGHT, design.DARK):
            for a in CFG["airlines"]:
                self.assertGreaterEqual(contrast(design.airline_color(CFG, a, mode), design.color("surface", mode)), 3)

    def test_no_colours_outside_the_token_list(self):
        for text in (design.COMPONENT_CSS, (ROOT / "report.py").read_text()):
            self.assertEqual(re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\(", text), [])

    def test_only_the_four_text_sizes(self):
        sizes = set(re.findall(r"font(?:-size)?: ?([\d.]+\w+)", design.COMPONENT_CSS))
        self.assertLessEqual(sizes, {"1.75rem", "1.25rem", "1rem", ".875rem"})


class Page(unittest.TestCase):
    def test_every_date_pair_can_be_chosen(self):
        html = page()
        for t in CFG["trips"]:
            self.assertIn(f'value="{t["id"]}"', html)
        self.assertEqual(html.count(" checked>"), 1)
        self.assertIsNone(re.search(r"__[A-Z_]+__", html))

    def test_old_price_is_last_seen_not_current(self):
        html = page(("main:SQ:day", 735, NOW - timedelta(days=16)), ("main:TR:day", 449, NOW))
        self.assertIn("Last seen at S$735 on 14 Dec", html)
        self.assertIn("last seen 14 Dec", html)
        self.assertIn("cheapest S$449", html)

    def test_old_price_is_not_the_cheapest(self):
        html = page(("main:SQ:day", 300, NOW - timedelta(days=16)), ("main:TR:day", 449, NOW))
        self.assertIn("cheapest S$449", html)

    def test_no_data_at_all(self):
        self.assertIn("No price yet", page())


if __name__ == "__main__":
    unittest.main()
