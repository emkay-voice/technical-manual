"""The Health page's findings as one issue in each repo they are about.

    python tools/issues.py            # what it would do
    python tools/issues.py --apply    # does it (gh, with GH_TOKEN allowed to write issues)

One issue per repo, labelled `technical-manual`: it says what doesn't agree and how to put it right.
The nightly run keeps it up to date – the text follows the findings – and closes it when nothing is
left. Only what is to fix (the Health page's yellow and red); its grey notes make no issue. Only
repos in the orgs of sources.yaml: a repo of someone else's (an extra) is left alone.
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402
import draft_bus  # noqa: E402

LABEL = "technical-manual"
LABEL_COLOUR = "22a7f0"
LABEL_ABOUT = "The technical manual's nightly check: the code and docs/bus.yaml don't agree"
MARK = "<!-- technical-manual:health -->"
SITE = "https://emkay.ai/technical-manual"
GUIDE = "https://github.com/emkay-voice/design/blob/main/guide/bus.md"
TITLE = "Technical manual: docs/bus.yaml and the code don't agree"

#: what to do about each kind of finding
HOW = {
    "no docs/bus.yaml":
        "The repo uses the bus but has no `docs/bus.yaml`. Draft one with the technical manual's "
        "`python tools/draft_bus.py <this repo> --write`, put the texts right (`when:` for what it sends, "
        "`does:` for what it hears) and commit it.",
    "docs/bus.yaml can't be read":
        "`docs/bus.yaml` isn't valid YAML. A text with `: ` in it needs quotes.",
    "sent in the code, not in docs/bus.yaml":
        "New messages the code sends: add them under `emits:`, each with a `when:`.",
    "heard in the code, not in docs/bus.yaml":
        "New messages the code listens to: add them under `listens:`, each with a `does:`.",
    "in docs/bus.yaml as sent, not seen in the code":
        "`docs/bus.yaml` says these are sent, but the code doesn't send them (any more). Take them out, or "
        "put the name right if it was renamed.",
    "in docs/bus.yaml as heard, not seen in the code":
        "`docs/bus.yaml` says these are heard, but nothing in the code listens to them (any more). Take them "
        "out, or put the name right if it was renamed.",
    "with no description":
        "These are in `docs/bus.yaml` without a text: give each a `when:` (sent) or `does:` (heard).",
    "its control-panel page sends it, but nobody listens":
        "A button or field on the repo's control-panel page sends these, and nothing in the family listens – "
        "the button does nothing. Usually a missing handler or a misspelt name.",
}


def how(what):
    if what in HOW:
        return HOW[what]
    for key, text in HOW.items():
        if key in what:
            return text
    return ""


def gh(*args, data=None, ok=(0,)):
    p = subprocess.run(["gh", *args], input=json.dumps(data) if data is not None else None,
                       capture_output=True, text=True)
    if p.returncode not in ok:
        raise RuntimeError(f"gh {' '.join(args)}: {p.stderr.strip()}")
    return json.loads(p.stdout) if p.stdout.strip() else None


def items_md(h):
    names = h.get("items")
    if names:
        return "\n".join(f"- `{n}`" for n in names)
    return "- " + re.sub(r"</?code>", "`", html.unescape(re.sub(r"<(?!/?code)[^>]+>", "", h["html"])))


SENT, HEARD = "sent in the code, not in docs/bus.yaml", "heard in the code, not in docs/bus.yaml"


def draft_md(path, found):
    """What docs/bus.yaml lacks, ready to put in it (tools/draft_bus.py). Nothing when the clone isn't there."""
    names = {what: [i for h in found.get(what, []) for i in h.get("items") or []] for what in (SENT, HEARD)}
    if not any(names.values()) or not path or not os.path.isdir(path):
        return []
    text = draft_bus.lacking(path, names[SENT], names[HEARD])
    out = ["### A draft to put in", "",
           "Each entry goes under the `emits:` or `listens:` that is there already. The texts are the code's own, "
           "where it has any: read them through, and write the ones that say `TODO`.", "", "```yaml",
           text.rstrip(), "```", ""]
    return out


def body(repo, found, path=None):
    out = [MARK,
           f"The [technical manual]({SITE}/) checks every night that this repo's `docs/bus.yaml` "
           f"([the format]({GUIDE})) and its code agree. This time it found:", ""]
    for what, hs in found.items():
        out += [f"### {what[0].upper() + what[1:]}", "", how(what), ""]
        seen = []
        for h in hs:
            for line in items_md(h).split("\n"):
                if line not in seen:
                    seen.append(line)
        out += seen + [""]
    out += draft_md(path, found)
    out += [f"The whole picture: [this repo in the manual]({SITE}/c-{repo}.html) · "
            f"[Health]({SITE}/health.html#{build.slug(repo)}).", "",
            "This issue is kept up to date by the nightly check, and closed by it when all agree – "
            "nothing to do here but fix the repo."]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="create, update and close the issues (else: say what)")
    ap.add_argument("--only", nargs="*", help="only these repo names")
    args = ap.parse_args()

    fam = build.Family(json.loads(build.CATALOG.read_text(encoding="utf-8")))
    orgs = set(yaml.safe_load((build.ROOT / "sources.yaml").read_text(encoding="utf-8")).get("orgs") or [])
    found = defaultdict(lambda: defaultdict(list))
    for h in build.health(fam):
        if h["level"] == "warn":
            found[h["repo"]][h["what"]].append(h)

    labelled = set()
    for name, r in sorted(fam.repos.items()):
        full = r.get("full") or ""
        if full.split("/")[0] not in orgs or (args.only and name not in args.only):
            continue
        try:
            open_ = gh("api", f"repos/{full}/issues?state=open&labels={LABEL}&per_page=10")
        except RuntimeError as e:        # issues turned off, or no access
            if name in found:
                print(f"? {full}: can't read its issues ({str(e)[:80]})")
            continue
        mine = [i for i in open_ or [] if MARK in (i.get("body") or "")]
        if name in found:
            text = body(name, found[name], r.get("path"))
            if mine:
                if mine[0]["body"].strip() != text.strip():
                    print(f"~ {full}#{mine[0]['number']}: updated")
                    if args.apply:
                        gh("api", "-X", "PATCH", f"repos/{full}/issues/{mine[0]['number']}", "--input", "-",
                           data={"body": text})
                else:
                    print(f"= {full}#{mine[0]['number']}: as it is")
            else:
                print(f"+ {full}: new issue ({', '.join(found[name])})")
                if args.apply:
                    if full not in labelled:
                        gh("api", f"repos/{full}/labels", "--input", "-", ok=(0, 1),
                           data={"name": LABEL, "color": LABEL_COLOUR, "description": LABEL_ABOUT})
                        labelled.add(full)
                    new = gh("api", f"repos/{full}/issues", "--input", "-",
                             data={"title": TITLE, "body": text, "labels": [LABEL]})
                    print(f"  {new['html_url']}")
        else:
            for i in mine:
                print(f"- {full}#{i['number']}: all agree now – closed")
                if args.apply:
                    gh("api", f"repos/{full}/issues/{i['number']}/comments", "--input", "-",
                       data={"body": "The nightly check finds that the code and `docs/bus.yaml` agree now. Closing."})
                    gh("api", "-X", "PATCH", f"repos/{full}/issues/{i['number']}", "--input", "-",
                       data={"state": "closed", "state_reason": "completed"})


if __name__ == "__main__":
    main()
