"""Last night and tonight: what changed in each repo, night by night (site.yaml: history).

Each build writes a slim snapshot of every repo (data/snapshot.json) next to the pages. The next build
fetches it back from the published site, compares, and adds tonight's changes to data/changes.json (the
last KEEP_NIGHTS nights) and a line of numbers to data/stats.json. No branch and no server: the site is
where last night is kept, and a night that fails just means the next one compares with the last good one.
The changes also become Atom feeds – everything, per owner, per repo.
"""
import json
import urllib.request
from xml.sax.saxutils import escape

#: how many nights of changes are kept
KEEP_NIGHTS = 60


def fetch(base, name):
    """data/<name> from the published site, or None (the first night, or the site can't be read)."""
    try:
        with urllib.request.urlopen(f"{base}data/{name}", timeout=30) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def diff(prev, cur):
    """What changed between two snapshots: [{"repo", "name", "kind", "what", "items"}], repo by repo."""
    out = []

    def add(full, name, kind, what, items=None):
        out.append({"repo": full, "name": name, "kind": kind, "what": what, **({"items": items} if items else {})})

    for full in sorted(set(cur) - set(prev)):
        add(full, cur[full]["name"], "new", f"joined the atlas ({cur[full].get('kind') or 'a repo'})")
    for full in sorted(set(prev) - set(cur)):
        add(full, prev[full]["name"], "gone", "left the atlas – archived, moved, or no longer found")
    for full in sorted(set(cur) & set(prev)):
        a, b, name = prev[full], cur[full], cur[full]["name"]
        if b.get("version") and a.get("version") != b.get("version"):
            add(full, name, "version", f"version {a.get('version') or '–'} → {b['version']}")
        for side, verb in (("emits", "sends"), ("listens", "hears")):
            new = sorted(set(b.get(side) or []) - set(a.get(side) or []))
            old = sorted(set(a.get(side) or []) - set(b.get(side) or []))
            if new:
                add(full, name, "messages", f"now {verb}", new)
            if old:
                add(full, name, "messages", f"no longer {verb}", old)
        if (a.get("warn") or 0) != (b.get("warn") or 0):
            better = (b.get("warn") or 0) < (a.get("warn") or 0)
            add(full, name, "health", f"Health: {a.get('warn') or 0} → {b.get('warn') or 0} to fix" + (" ✓" if better else ""))
        la, lb = (a.get("lint") or [0, 0])[0], (b.get("lint") or [0, 0])[0]
        if la != lb:
            add(full, name, "lint", f"ovos-spec-lint errors in locale/: {la} → {lb}" + (" ✓" if lb < la else ""))
        off = sorted(set(a.get("legacy") or []) - set(b.get("legacy") or []))
        on = sorted(set(b.get("legacy") or []) - set(a.get("legacy") or []))
        if off:
            add(full, name, "legacy", "moved off legacy names ✓", off)
        if on:
            add(full, name, "legacy", "started using legacy names", on)
        new = sorted(set(b.get("deps") or []) - set(a.get("deps") or []))
        old = sorted(set(a.get("deps") or []) - set(b.get("deps") or []))
        if new:
            add(full, name, "deps", "now built on", new)
        if old:
            add(full, name, "deps", "no longer built on", old)
        for ch in sorted(set(a.get("channels") or {}) | set(b.get("channels") or {})):
            ra, rb = (a.get("channels") or {}).get(ch), (b.get("channels") or {}).get(ch)
            if ra != rb:
                add(full, name, "channel", f"OVOS {ch}: {ra or 'not in it'} → {rb or 'not in it'}")
        pa, pb = a.get("pypi"), b.get("pypi")
        if pb and "pypi" in a and pa != pb:
            if not pa:
                add(full, name, "pypi", f"now on PyPI: {pb[1]}")
            else:
                if pb[0] != pa[0]:
                    add(full, name, "pypi", f"released on PyPI: {pb[0]} (was {pa[0]})")
                if pb[1] != pa[1] and pb[1] != pb[0]:
                    add(full, name, "pypi", f"pre-release on PyPI: {pb[1]}")
        if a.get("languages") != b.get("languages") and b.get("languages") is not None:
            add(full, name, "languages", f"languages: {a.get('languages') or 0} → {b['languages']}")
    return out


def merge(previous, date, made, changes):
    """Tonight's changes added to the nights kept (a second build the same day adds to that night)."""
    nights = [n for n in (previous or []) if isinstance(n, dict) and n.get("date")]
    key = lambda c: (c["repo"], c["kind"], c["what"], tuple(c.get("items") or []))
    if nights and nights[0]["date"] == date:
        seen = {key(c) for c in nights[0]["changes"]}
        nights[0]["changes"] += [c for c in changes if key(c) not in seen]
        nights[0]["made"] = made
    else:
        nights.insert(0, {"date": date, "made": made, "changes": changes, **({} if previous else {"first": True})})
    return nights[:KEEP_NIGHTS]


def stats(previous, date, numbers):
    """One line of numbers per night, for timelines; a second build the same day replaces that night's."""
    lines = [s for s in (previous or []) if isinstance(s, dict) and s.get("date") != date]
    return lines + [{"date": date, **numbers}]


def atom(feed_id, title, self_url, alt_url, entries):
    """An Atom feed. entries: [{"id", "title", "updated" (YYYY-MM-DD), "link", "html"}], newest first."""
    updated = (entries[0]["updated"] if entries else "2026-12-20") + "T04:00:00Z"
    out = ['<?xml version="1.0" encoding="utf-8"?>', '<feed xmlns="http://www.w3.org/2005/Atom">',
           f"<id>{escape(feed_id)}</id>", f"<title>{escape(title)}</title>", f"<updated>{updated}</updated>",
           f'<link rel="self" href="{escape(self_url)}"/>', f'<link rel="alternate" href="{escape(alt_url)}"/>',
           "<author><name>OVOS Atlas</name></author>"]
    for e in entries:
        out += ["<entry>", f"<id>{escape(e['id'])}</id>", f"<title>{escape(e['title'])}</title>",
                f"<updated>{e['updated']}T04:00:00Z</updated>", f'<link href="{escape(e["link"])}"/>',
                f'<content type="html">{escape(e["html"])}</content>', "</entry>"]
    out.append("</feed>")
    return "\n".join(out) + "\n"
