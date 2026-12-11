# -*- coding: utf-8 -*-
"""Homepage and Featured rail settings from page-rails.json.

build-sections.py builds both pages from it, and refresh_rails.py refills
Featured's New This Week with the same numbers on every deploy, so the two
can't drift apart. A missing or bad setting fails with where it is, instead
of a page quietly coming out different.
Tests: python -m unittest scripts/builders/page_rails_test.py
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "page-rails.json")
NAME = "page-rails.json"


def _get(data, path):
    for key in path:
        if not isinstance(data, dict) or key not in data:
            raise ValueError("%s: missing %s" % (NAME, ".".join(path)))
        data = data[key]
    return data


def _text(v):
    return isinstance(v, str) and v.strip() != ""


def _count(data, path, minimum=0):
    v = _get(data, path)
    # bool is an int in Python; true/false is never a count
    if isinstance(v, bool) or not isinstance(v, int) or v < minimum:
        raise ValueError("%s: %s must be a whole number, %d or more" % (NAME, ".".join(path), minimum))
    return v


def _keys(data, path, themed_keys):
    v = _get(data, path)
    if not isinstance(v, list) or not all(_text(k) for k in v):
        raise ValueError("%s: %s must be a list of rail keys" % (NAME, ".".join(path)))
    dupes = sorted({k for k in v if v.count(k) > 1})
    if dupes:
        raise ValueError("%s: %s lists %s twice" % (NAME, ".".join(path), ", ".join(dupes)))
    if themed_keys is not None:
        unknown = [k for k in v if k not in themed_keys]
        if unknown:
            raise ValueError("%s: %s has no rail named %s in themed_rails.py" % (NAME, ".".join(path), ", ".join(unknown)))
    return list(v)


def _ids(data, path):
    v = _get(data, path)
    if not isinstance(v, list) or not all(_text(x) for x in v):
        raise ValueError("%s: %s must be a list of video ids" % (NAME, ".".join(path)))
    return list(v)


def _picks(data, path):
    v = _get(data, path)
    if not isinstance(v, list):
        raise ValueError("%s: %s must be a list" % (NAME, ".".join(path)))
    rows = []
    for i, p in enumerate(v):
        where = "%s: %s[%d]" % (NAME, ".".join(path), i)
        for f in ("id", "channel", "title"):
            if not isinstance(p, dict) or not _text(p.get(f)):
                raise ValueError("%s needs a %s" % (where, f))
        for f in ("duration", "tag"):
            if f in p and not _text(p[f]):
                raise ValueError("%s: %s can't be empty (leave it out instead)" % (where, f))
        # the same 5-field shape build-sections.py reel_cell takes
        rows.append((p["id"], p["channel"], p["title"], p.get("duration"), p.get("tag")))
    ids = [r[0] for r in rows]
    dupes = sorted({x for x in ids if ids.count(x) > 1})
    if dupes:
        raise ValueError("%s: %s lists %s twice" % (NAME, ".".join(path), ", ".join(dupes)))
    return rows


def parse(data, themed_keys=None):
    """Settings as plain values. themed_keys, when given, are the rail keys
    themed_rails.py defines; a page naming any other rail fails."""
    nw = ("featured", "newThisWeek")
    hero = _get(data, ("featured", "hero"))
    for f in ("id", "kicker", "title"):
        if not isinstance(hero, dict) or not _text(hero.get(f)):
            raise ValueError("%s: featured.hero needs a %s" % (NAME, f))
    return {
        "home": {
            "category_rails": _keys(data, ("home", "categoryRails"), themed_keys),
            "category_min_cards": _count(data, ("home", "categoryMinCards")),
            "hero_series_ids": _ids(data, ("home", "heroSeriesIds")),
            "trending_fallback_count": _count(data, ("home", "trendingFallback", "count"), 1),
            "trending_just_added_days": _count(data, ("home", "trendingFallback", "justAddedDays")),
        },
        "featured": {
            "hero": (hero["id"], hero["kicker"], hero["title"]),
            "new": _count(data, nw + ("newest",), 1),
            "spread": _count(data, nw + ("spread",)),
            "spread_days": _count(data, nw + ("spreadDays",), 1),
            "spread_per_channel": _count(data, nw + ("spreadPerChannel",), 1),
            "min_cards": _count(data, nw + ("minCards",), 1),
            "just_added_days": _count(data, nw + ("justAddedDays",)),
            "editors_picks": _picks(data, nw + ("editorsPicks",)),
            "themed_rails": _keys(data, ("featured", "themedRails"), themed_keys),
        },
    }


def load(path=CONFIG, themed_keys=None):
    with open(path, encoding="utf-8") as f:
        return parse(json.load(f), themed_keys)
