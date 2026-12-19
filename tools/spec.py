"""Read OpenVoiceOS' message spec (github.com/OpenVoiceOS/message_spec) as bus.yaml-like data.

Each page there has, per class, a "Listens to" and an "Emits" table:

    | Message Type | Message Data | Description | Response Type(s) | handled by |
    | `speak`      | 'utterance': str<br>'lang': str | generates … | | self.handle_speak |

parse(path) gives {"emits": {message: {...}}, "listens": {message: {...}}} in the shape of a
repo's docs/bus.yaml – "when" for what is sent, "does" for what is heard, "data" and "reply" –
so the rest of the tools read it the same way. Nothing else is assumed about the page.
"""
import re

SIDE = re.compile(r"^#{1,4}\s*(emits|listens\s+to)\b", re.I)
CLASS = re.compile(r"^#{1,3}\s+(.+?)\s*$")
TICKS = re.compile(r"`([^`]+)`")
KEY = re.compile(r"""['"]?([A-Za-z_][\w\-]*)['"]?\s*:\s*(.+)""")


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def clean(text):
    text = re.sub(r"<br\s*/?>", " ", text or "")
    return re.sub(r"\s+", " ", TICKS.sub(r"\1", text)).strip()


def data(cell):
    """'utterance': str<br>'lang': str -> {"utterance": "str", "lang": "str"}."""
    out = {}
    for part in re.split(r"<br\s*/?>|,\s*(?=['\"])", cell or ""):
        m = KEY.match(part.strip().strip("{}").strip())
        if m:
            out[m.group(1)] = clean(m.group(2)).rstrip("}").strip() or "?"
    return out


def parse(path):
    doc = {"emits": {}, "listens": {}}
    side, cls, cols = None, None, None
    for line in open(path, encoding="utf-8").read().splitlines():
        s = SIDE.match(line)
        if s:
            side = "emits" if s.group(1).lower().startswith("emit") else "listens"
            cols = None
            continue
        c = CLASS.match(line)
        if c:
            side, cols, cls = None, None, c.group(1)
            continue
        if not side or not line.lstrip().startswith("|"):
            continue
        row = cells(line)
        if cols is None:
            head = [h.lower() for h in row]
            find = lambda *words: next((i for i, h in enumerate(head) if any(w in h for w in words)), None)
            cols = {"name": find("message type", "message"), "data": find("data"),
                    "text": find("description"), "reply": find("response")}
            continue
        if set("".join(row)) <= set("-: "):
            continue
        get = lambda k: row[cols[k]] if cols.get(k) is not None and cols[k] < len(row) else ""
        names = TICKS.findall(get("name")) or [clean(get("name"))]
        text = clean(get("text"))
        reply = [n for n in TICKS.findall(get("reply")) if n]
        for name in names:
            name = name.strip()
            if not name or " " in name:
                continue
            info = {"when" if side == "emits" else "does": text} if text else {}
            if data(get("data")):
                info["data"] = data(get("data"))
            if reply:
                # on the emits side the column says what it answers, on the listens side what it answers with
                info["reply" if side == "listens" else "answers"] = reply if len(reply) > 1 else reply[0]
            if cls:
                info["class"] = cls
            doc[side].setdefault(name, info)
    return doc


if __name__ == "__main__":
    import json
    import sys
    for p in sys.argv[1:]:
        d = parse(p)
        print(p, len(d["emits"]), "sent,", len(d["listens"]), "heard")
        print(json.dumps(dict(list(d["listens"].items())[:3]), indent=1))
