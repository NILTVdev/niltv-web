# Run: python -m unittest scripts/builders/page_rails_test.py
import copy
import io
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import page_rails as pr

GOOD = {
    "home": {
        "categoryRails": ["cat-a", "cat-b"],
        "categoryMinCards": 8,
        "heroSeriesIds": ["s1", "s2"],
        "trendingFallback": {"count": 9, "justAddedDays": 7},
    },
    "featured": {
        "hero": {"id": "h", "kicker": "Our Athletes", "title": "Hero"},
        "newThisWeek": {
            "newest": 10, "spread": 8, "spreadDays": 21, "spreadPerChannel": 2,
            "minCards": 8, "justAddedDays": 7,
            "editorsPicks": [
                {"id": "p1", "channel": "A TV", "title": "One", "duration": "0:05", "tag": "Just Added"},
                {"id": "p2", "channel": "B TV", "title": "Two"},
            ],
        },
        "themedRails": ["t1"],
    },
}
THEMED = {"cat-a", "cat-b", "t1"}


def themed_keys():
    """The rail keys themed_rails.py defines, loaded the way build-sections.py does."""
    ns = {"wide_card": lambda *a, **k: "", "CDN": ""}
    exec(io.open(os.path.join(HERE, "themed_rails.py"), encoding="utf-8").read(), ns)
    return set(ns["THEMED"])


class PageRails(unittest.TestCase):
    def test_values(self):
        got = pr.parse(GOOD, THEMED)
        self.assertEqual(got["home"], {
            "category_rails": ["cat-a", "cat-b"], "category_min_cards": 8,
            "hero_series_ids": ["s1", "s2"],
            "trending_fallback_count": 9, "trending_just_added_days": 7,
        })
        f = got["featured"]
        self.assertEqual(f["hero"], ("h", "Our Athletes", "Hero"))
        self.assertEqual((f["new"], f["spread"], f["spread_days"], f["spread_per_channel"], f["min_cards"], f["just_added_days"]),
                         (10, 8, 21, 2, 8, 7))
        # duration and tag are optional; missing ones come back as None
        self.assertEqual(f["editors_picks"], [("p1", "A TV", "One", "0:05", "Just Added"), ("p2", "B TV", "Two", None, None)])
        self.assertEqual(f["themed_rails"], ["t1"])

    def test_empty_lists_are_allowed(self):
        data = copy.deepcopy(GOOD)
        data["home"]["categoryRails"] = []
        data["featured"]["newThisWeek"]["editorsPicks"] = []
        got = pr.parse(data, THEMED)
        self.assertEqual(got["home"]["category_rails"], [])
        self.assertEqual(got["featured"]["editors_picks"], [])

    def test_bad_files_fail_with_where(self):
        nw = lambda d: d["featured"]["newThisWeek"]
        cases = [
            (lambda d: d.pop("home"), "missing home.categoryRails"),
            (lambda d: nw(d).pop("spread"), "missing featured.newThisWeek.spread"),
            (lambda d: nw(d).update(newest=0), "newThisWeek.newest must be a whole number, 1 or more"),
            (lambda d: nw(d).update(spreadDays="21"), "spreadDays must be a whole number"),
            (lambda d: d["home"].update(categoryMinCards=True), "categoryMinCards must be a whole number"),
            (lambda d: d["home"].update(categoryMinCards=-1), "categoryMinCards must be a whole number, 0 or more"),
            (lambda d: d["home"]["categoryRails"].append("cat-zzz"), "no rail named cat-zzz"),
            (lambda d: d["home"]["categoryRails"].append("cat-a"), "categoryRails lists cat-a twice"),
            (lambda d: d["featured"].update(themedRails="t1"), "themedRails must be a list of rail keys"),
            (lambda d: d["home"]["heroSeriesIds"].append(""), "heroSeriesIds must be a list of video ids"),
            (lambda d: d["featured"]["hero"].pop("title"), "featured.hero needs a title"),
            (lambda d: nw(d)["editorsPicks"][1].pop("channel"), r"editorsPicks\[1\] needs a channel"),
            (lambda d: nw(d)["editorsPicks"][0].update(tag=" "), r"editorsPicks\[0\]: tag can't be empty"),
            (lambda d: nw(d)["editorsPicks"].append({"id": "p1", "channel": "C", "title": "Again"}), "lists p1 twice"),
        ]
        for change, message in cases:
            data = copy.deepcopy(GOOD)
            change(data)
            with self.assertRaisesRegex(ValueError, message):
                pr.parse(data, THEMED)

    def test_rail_keys_unchecked_without_themed_keys(self):
        # refresh_rails.py only needs the New This Week numbers
        data = copy.deepcopy(GOOD)
        data["home"]["categoryRails"].append("anything")
        self.assertIn("anything", pr.parse(data)["home"]["category_rails"])

    def test_real_file_is_valid(self):
        got = pr.load(themed_keys=themed_keys())
        self.assertTrue(got["home"]["category_rails"])
        self.assertTrue(got["featured"]["themed_rails"])
        self.assertGreaterEqual(got["featured"]["new"] + got["featured"]["spread"], got["featured"]["min_cards"])


if __name__ == "__main__":
    unittest.main()
