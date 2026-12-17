"""The combined calendar's own tests: python3 -I -m unittest discover -s tests -v"""
import contextlib
import datetime as dt
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import combine  # noqa: E402


class Combine(unittest.TestCase):
    def test_offline_build_uses_the_kept_copies(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as buf:
            combine.build(d, offline=True, today=dt.date(2026, 12, 17))
            page = open(os.path.join(d, "index.html"), encoding="utf-8").read()
        self.assertIn("as of", buf.getvalue())
        for h in combine.homes():
            self.assertIn(h["calendar"], page)  # each home's card links straight to its calendar
        self.assertIn("Each home's own calendar", page)

    def test_a_home_with_no_copy_does_not_stop_the_build(self):
        hs = combine.homes()
        saved = combine.homes
        combine.homes = lambda: hs + [{"slug": "nowhere", "name": "Nowhere yet", "calendar": "https://example.invalid/calendar/"}]
        try:
            with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as buf:
                combine.build(d, offline=True, today=dt.date(2026, 12, 17))
                page = open(os.path.join(d, "index.html"), encoding="utf-8").read()
        finally:
            combine.homes = saved
        self.assertIn("Nowhere yet: unreachable", buf.getvalue())
        self.assertIn("Could not be read today", page)

    def test_google_link_keeps_the_rule_and_zone(self):
        e = {"all_day": False, "start": "2026-12-23T10:30:00", "end": "2026-12-23T12:00:00", "title": "A gathering",
             "summary": "Words.", "url": "https://example.org/e/x/", "where": "online", "timezone": "America/New_York",
             "repeat": "FREQ=WEEKLY;BYDAY=WE"}
        link = combine.google_link(e)
        self.assertIn("dates=20261223T103000%2F20261223T120000", link)
        self.assertIn("ctz=America%2FNew_York", link)
        self.assertIn("recur=RRULE%3AFREQ%3DWEEKLY%3BBYDAY%3DWE", link)


if __name__ == "__main__":
    unittest.main()
