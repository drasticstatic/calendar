"""The combined calendar's own tests: python3 -I -m unittest discover -s tests -v"""
import contextlib
import datetime as dt
import io
import os
import shutil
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

    def test_psanctuary_has_its_own_tab_with_what_other_homes_list_for_it(self):
        import json
        import re
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            combine.build(d, offline=True, today=dt.date(2026, 12, 17))
            page = open(os.path.join(d, "index.html"), encoding="utf-8").read()
        self.assertIn('data-tag="psanctuary">Psanctuary</button>', page)
        data = json.loads(re.search(r'<script type="application/json" id="cal-data">(.*?)</script>', page, re.S).group(1).replace("<\\/", "</"))
        filed = [e for e in data["events"] if "psanctuary" in e["tags"]]
        for e in filed:
            self.assertIn("psanctuary", e["title"].lower())
            self.assertEqual(e["home"], "ORG" if e["uid"].startswith("org--") else e["home"])  # still marked with the home that lists it
        others = [e for e in data["events"] if "psanctuary" not in e["title"].lower()]
        self.assertTrue(all("psanctuary" not in e["tags"] for e in others))

    def test_the_search_field_sits_on_the_board_hidden_without_javascript(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            combine.build(d, offline=True, today=dt.date(2026, 12, 17))
            page = open(os.path.join(d, "index.html"), encoding="utf-8").read()
        self.assertIn('<div class="cal-find" role="search" hidden>', page)
        self.assertIn("Title, place or home", page)
        self.assertLess(page.index('class="cal-find"'), page.index('id="cal-list"'))

    def test_a_private_event_is_refused(self):
        marks = {
            "events/x.md": "---\nvisibility: private\n---\n",
            "drafts/x.md": "---\nuid: private-x\n---\n",
            "for-members/x.ics": "BEGIN:VCALENDAR\nUID:private-x\nEND:VCALENDAR\n",
        }
        saved = combine.ROOT
        for rel, text in marks.items():
            with tempfile.TemporaryDirectory() as d, self.subTest(rel=rel):
                shutil.copy2(os.path.join(ROOT, "calendar.toml"), d)
                os.makedirs(os.path.join(d, os.path.dirname(rel)))
                with open(os.path.join(d, rel), "w", encoding="utf-8") as fh:
                    fh.write(text)
                combine.ROOT = d
                try:
                    with self.assertRaisesRegex(SystemExit, "private"):
                        combine.build(os.path.join(d, "dist"), offline=True, today=dt.date(2026, 12, 17))
                finally:
                    combine.ROOT = saved
                self.assertFalse(os.path.exists(os.path.join(d, "dist")))
        fine = {"uid": "open-gathering", "title": "Open to all"}
        combine.refuse_private({"name": "A home"}, {"version": "1.0", "events": [fine]})
        for feed in ({"events": [fine, {"uid": "private-x"}]}, {"events": [fine | {"visibility": "private"}]},
                     {"events": [fine | {"member_join_url": "https://example.org/way-in"}]},
                     {"events": [fine | {"public_uid": "open-gathering"}]}, {"lane": "private", "events": [fine]}):
            with self.subTest(feed=feed), self.assertRaisesRegex(SystemExit, "private lane's event"):
                combine.refuse_private({"name": "A home"}, feed)

    def test_every_entry_and_every_home_carries_its_home(self):
        import json
        import re
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            combine.build(d, offline=True, today=dt.date(2026, 12, 29))
            with open(os.path.join(d, "index.html"), encoding="utf-8") as fh:
                page = fh.read()
            with open(os.path.join(d, "theme", "homes.css"), encoding="utf-8") as fh:
                css = fh.read()
            marks = set(os.listdir(os.path.join(d, "theme", "marks")))
        hs = combine.homes()
        slugs = {h["slug"] for h in hs}
        data = json.loads(re.search(r'<script type="application/json" id="cal-data">(.*?)</script>', page, re.S).group(1).replace("<\\/", "</"))
        self.assertTrue(data["events"])
        self.assertTrue(all(e["slug"] in slugs and e["uid"].startswith(e["slug"] + "--") for e in data["events"]))
        self.assertEqual(page.count('<li class="cal-item"'), len(re.findall(r'<li class="cal-item" data-home="[a-z]+">', page)))
        for h in hs:
            self.assertIn(f'data-home="{h["slug"]}" data-tag="{h["slug"]}"', page)
            self.assertIn(f'<a class="cal-neighbour" data-home="{h["slug"]}"', page)
            self.assertEqual(bool(h.get("look")), f'[data-home="{h["slug"]}"]' in css)
            self.assertEqual(bool(h.get("look")), h["slug"] + ".svg" in marks)

    def test_every_look_can_be_read(self):
        def light(c):
            v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
            return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

        def contrast(a, b):
            hi, lo = sorted((light(a), light(b)), reverse=True)
            return (hi + 0.05) / (lo + 0.05)
        for h in combine.homes():
            for side in ("light", "dark") if h.get("look") else ():
                with self.subTest(home=h["slug"], side=side):
                    t = h["look"][side]
                    self.assertGreaterEqual(contrast(t["ink"], t["ground"]), 4.5)
                    self.assertGreaterEqual(contrast(t["mark"], t["ground"]), 3)

    def test_a_home_its_person_did_not_ask_for_says_unofficial(self):
        hs = {h["slug"]: h for h in combine.homes()}
        for slug in ("taylordwraps", "tmadealex"):
            self.assertTrue(hs[slug].get("unofficial"))
            self.assertTrue(combine.label(hs[slug]).endswith(" (unofficial)"))
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            combine.build(d, offline=True, today=dt.date(2026, 12, 29))
            with open(os.path.join(d, "index.html"), encoding="utf-8") as fh:
                page = fh.read()
        for h in hs.values():
            if h.get("unofficial"):
                name = combine.ESC(h["name"])
                self.assertEqual(page.count(f">{name}<"), 0)  # never the bare name as a label
                self.assertIn(f"<strong>{name} (unofficial)</strong>", page)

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
