"""Draft a repo's docs/bus.yaml from its code – to read through, not to commit as it is.

    python tools/draft_bus.py PATH [--write]

Reads the checkout at PATH the way tools/scan.py does and prints a
docs/bus.yaml with every message the code sends and hears. Where the repo's
own Markdown (README.md, SPEC.md, docs/*.md) already describes a message in a
table – a row starting with the message in backticks – its data and text are
taken from there. Everything else gets `TODO`, which the Health page reports
until it is written.

An existing docs/bus.yaml is kept: only what it lacks is added (with TODO),
and nothing it says is changed. --write writes the file; without it the draft
is printed.
"""
import argparse
import glob
import os
import re
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan  # noqa: E402

HEADER = """\
# The bus messages this repo sends and hears – read by the Emkay technical manual
# (emkay.ai/technical-manual), format: github.com/emkay-voice/design/blob/main/guide/bus.md
"""


def table_rows(path):
    """{message: (data, text)} from Markdown tables whose first cell is `a.message`."""
    rows = {}
    files = [os.path.join(path, f) for f in ("README.md", "SPEC.md", "LENDING.md")]
    files += glob.glob(os.path.join(path, "docs", "*.md"))
    for f in files:
        head = None
        for line in scan.read(f).splitlines():
            if not line.startswith("|"):
                head = None
                continue
            cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
            if set("".join(cells)) <= set("-: "):
                continue
            if head is None:
                head = [c.lower() for c in cells]
                continue
            m = re.fullmatch(r"`([^`]+)`(?:\s*/\s*`[^`]+`)*", cells[0])
            if not m or not scan.good(m.group(1)):
                continue
            data, text, reply, group = "", "", "", ""
            for h, c in zip(head[1:], cells[1:]):
                if c in ("", "–", "-"):
                    continue
                if h.startswith("data"):
                    data = c
                elif h.startswith("group") and c in ("read", "control", "admin"):
                    group = c
                elif h.startswith("respon") or h.startswith("answer") or h.startswith("reply"):
                    reply = c
                else:
                    text = (text + "; " if text else "") + c
            for name in re.findall(r"`([^`]+)`", cells[0]):
                rows.setdefault(name, (data, text, reply, group))
    return rows


#: names that keep their capital at the start of a line
PROPER = ("Emkay", "OVOS", "OpenVoiceOS", "Home Assistant", "My Emkay", "Day Plan", "Planlagt", "Guardian",
          "Blocks", "HiveMind", "Music Assistant", "Mycroft", "OCP", "Piper", "Whisper", "GitHub")


def clean(text):
    text = re.sub(r"\s+", " ", re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text.replace("`", ""))).strip()
    text = text.replace(" - ", " – ").rstrip(".")
    # a line, not a sentence: "Answer a search" -> "answer a search" (names and acronyms kept)
    if text[:1].isupper() and not text[:2].isupper() and not re.match(r"[A-Z][a-z]+[A-Z]", text) \
            and not re.match(r"[A-Z][\w']*\s+[A-Z]", text) and not text.startswith(PROPER):
        text = text[0].lower() + text[1:]
    return text


def from_code(recs, docs, side, handlers=()):
    """The handler's docstring (hears), or the docstring of the function that sends it."""
    key = "handler" if side == "listens" else "in"
    names = [r.get(key) for r in recs] + (list(handlers) if side == "listens" else [])
    for f in names:
        if f and f != "lambda" and docs.get(f):
            return docs[f]
    return ""


def entry(name, found, rows, side, docs=None, handlers=None):
    data, text, reply, group = rows.get(name, ("", "", "", ""))
    text = text or clean(from_code(found.get(name, []), docs or {}, side, (handlers or {}).get(name, ())))
    keys = sorted({k for r in found.get(name, []) for k in (r.get("data") or [])})
    e = {("when" if side == "emits" else "does"): clean(text) or "TODO"}
    if data and data not in ("–", "-"):
        e["data"] = clean(data)
    elif keys:
        e["data"] = {k: "TODO" for k in keys}
    if reply and side == "listens":
        e["reply"] = clean(reply)
    if group:
        e["group"] = group
    return e


def draft(path):
    found, _ = scan.scan_python(path)
    scan.scan_js(path, found)
    rows = table_rows(path)
    old = scan.busdoc(path) or {}
    out = {"emits": dict(old.get("emits") or {}), "listens": dict(old.get("listens") or {})}
    for side in ("emits", "listens"):
        for name in sorted(found[side]):
            if name not in out[side]:
                out[side][name] = entry(name, found[side], rows, side, found["func_docs"], found["msg_handlers"])
    for d in found["dynamic"]:
        out.setdefault("note", "")
    names = [f'{d["file"]}:{d["line"]} {d["expr"]}' for d in found["dynamic"]]
    return out, names


def lacking(path, sent=(), heard=()):
    """The entries docs/bus.yaml lacks, as YAML to put in it: for the messages named, with the text the code or
    the repo's own Markdown has for them, else TODO. "" when none is named."""
    if not sent and not heard:
        return ""
    found, _ = scan.scan_python(path)
    scan.scan_js(path, found)
    rows = table_rows(path)
    out = {}
    for side, names in (("emits", sent), ("listens", heard)):
        for name in sorted(names):
            if side == "emits" and name.removesuffix(".response") in heard:
                continue                # its question is new too: the answer is that one's `reply`
            e = entry(name, found[side], rows, side, found["func_docs"], found["msg_handlers"])
            if side == "listens" and name + ".response" in sent:
                keys = sorted({k for r in found["emits"].get(name + ".response", []) for k in r.get("data") or []})
                e.setdefault("reply", "{" + ", ".join(keys) + "}" if keys else "TODO")
            out.setdefault(side, {})[name] = e
    return yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=100)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    out, dynamic = draft(args.path)
    note = ""
    if dynamic:
        note = ("# Names the code builds while it runs – add the messages they make above:\n" +
                "".join(f"#   {d}\n" for d in dynamic))
    out.pop("note", None)
    body = HEADER + note + "\n" + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=100)
    if args.write:
        os.makedirs(os.path.join(args.path, "docs"), exist_ok=True)
        with open(os.path.join(args.path, "docs", "bus.yaml"), "w", encoding="utf-8") as f:
            f.write(body)
        print("wrote", os.path.join(args.path, "docs", "bus.yaml"))
    else:
        print(body)


if __name__ == "__main__":
    main()
