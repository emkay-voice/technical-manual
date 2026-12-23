"""Do a repo's code and its docs/bus.yaml agree? For a pull request, before it is merged.

    python tools/check_bus.py PATH [--name REPO]

Reads the checkout at PATH the way the nightly manual does and says what the Health page would say about
this repo alone, with a draft of what docs/bus.yaml lacks. Ends with 1 when there is something to put right.
What takes the whole family to see (a button nobody listens to) is left to the nightly check.

In GitHub Actions (.github/workflows/bus.yml, which the repos call) it is shown on the pull request's
files and in the run's summary.
"""
import argparse
import json
import os
import sys
import tempfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402
import issues  # noqa: E402
import scan  # noqa: E402


def findings(path, name, base):
    """{what: [finding]} – the Health page's "to fix" about docs/bus.yaml."""
    topics = scan.spec_topics(base)
    repo = {"name": name, "full": f"emkay-voice/{name}", "about": "", "topics": [], "branch": "main",
            "family": "emkay-voice"}
    catalog = {"made": "", "repos": [scan.scan(repo, path) | {"path": path}], "spectools": topics}
    fam = build.Family(json.loads(json.dumps(catalog, default=list)))
    out = defaultdict(list)
    for h in build.health(fam):
        fix = h["level"] == "warn" or h["what"] == build.NO_DOC
        if fix and "docs/bus.yaml" in h["what"]:
            out[h["what"]].append(h)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("path")
    ap.add_argument("--name", help="the repo's name (else the folder's)")
    args = ap.parse_args()
    path = os.path.abspath(args.path)
    name = args.name or os.path.basename(path)
    with tempfile.TemporaryDirectory() as base:
        found = findings(path, name, base)
    if not found:
        print("The code and docs/bus.yaml agree.")
        return 0
    text = [f"## docs/bus.yaml and the code don't agree ([the format]({issues.GUIDE}))", ""]
    for what, hs in found.items():
        text += [f"### {what[0].upper() + what[1:]}", "", issues.how(what), ""]
        text += [issues.items_md(h) for h in hs] + [""]
        if os.environ.get("GITHUB_ACTIONS"):
            names = ", ".join(i for h in hs for i in h.get("items") or [])
            print(f"::error file=docs/bus.yaml,title=docs/bus.yaml::{what}{': ' if names else ''}{names}")
    text = "\n".join(text + issues.draft_md(path, found))
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
