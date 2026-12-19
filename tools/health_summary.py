"""The Health page in short, as Markdown – for the workflow run's summary.

    python tools/health_summary.py
"""
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402


def main():
    fam = build.Family(json.loads(build.CATALOG.read_text(encoding="utf-8")))
    items = build.health(fam)
    uses = sum(1 for r in fam.repos.values() if r["emits"] or r["listens"] or r["dynamic"])
    documented = sum(1 for r in fam.repos.values() if r.get("busdoc") and not r["busdoc"].get("error"))
    print(f"## {build.S['title']}, {fam.made}\n")
    print(f"{len(fam.repos)} repos, {len(fam.msgs)} bus messages. "
          f"{documented} of the {uses} repos that use the bus are described ({build.S['doc']}).\n")
    print("| Finding | Repos |\n|---|---|")
    for what, n in Counter(h["what"] for h in items).most_common():
        print(f"| {what} | {n} |")


if __name__ == "__main__":
    main()
