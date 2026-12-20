"""OpenVoiceOS' ovos-spec-tools, read for the manual and the atlas: the bus topics its specifications define.

ovos_spec_tools/messages.py has
- SpecMessage: the ovos.* topics, each with a comment that cites the spec clause that owns it
  (`SPEAK = "ovos.utterance.speak"` under `# --- OVOS-PIPELINE-1 … ---`, with `#: §9.6 — …` above it)
- MIGRATION_MAP: the Mycroft-era name of each one (`"speak": SpecMessage.SPEAK`). ovos-bus-client bridges
  the two while running, so a message sent under one name is heard under the other.

The file is read as text and parsed (ast), never imported, so no dependency is needed.
"""
import ast
import re

#: OVOS-PIPELINE-1, AUDIO-1, OVOS-INTENT-4 … (a spec document's name)
DOC = r"(?:OVOS-)?[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-\d+"
CLAUSE = re.compile(rf"({DOC})?\s*(§§?\s*[\d.]+(?:[–-][\d.]+)?)?")
HEADER = re.compile(rf"#\s*---\s*({DOC})")


def _clause(text, section):
    """'OVOS-PIPELINE-1 §9.6' from a comment, using the section's document when it names only a §."""
    for m in CLAUSE.finditer(text or ""):
        doc, par = m.group(1), m.group(2)
        if not doc and not par:
            continue
        doc = doc or section
        if doc and not doc.startswith("OVOS-"):
            doc = "OVOS-" + doc
        return " ".join(x for x in (doc, (par or "").replace(" ", "")) if x)
    return section


def _about(text):
    """The comment without its clause: what the topic is for."""
    text = re.sub(rf"^\s*(?:{DOC})?\s*§§?\s*[\d.]+(?:[–-][\d.]+)?\s*[—–-]*\s*", "", text or "").strip()
    return text[:1].upper() + text[1:] if text else ""


def parse(source):
    """{"topics": {topic: {"name", "spec", "about"}}, "migration": {legacy: {"topic", "spec"}}}"""
    tree = ast.parse(source)
    lines = source.splitlines()
    topics, migration = {}, {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "SpecMessage":
            section, doc = None, []
            first = node.body[0].end_lineno if node.body else node.lineno
            by_line = {s.lineno: s for s in node.body if isinstance(s, ast.Assign)}
            for i in range(first, (node.end_lineno or first) + 1):
                line = lines[i - 1].strip() if i - 1 < len(lines) else ""
                h = HEADER.match(line)
                if h:
                    section, doc = h.group(1), []
                    if not section.startswith("OVOS-"):
                        section = "OVOS-" + section
                elif line.startswith("#:"):
                    doc.append(line[2:].strip())
                elif line.startswith("#"):
                    doc = []
                elif i in by_line:
                    s = by_line[i]
                    if (len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)
                            and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str)):
                        inline = line.split("#", 1)[1].strip() if "#" in line.split("=", 1)[1] else ""
                        text = " ".join(doc) or inline
                        topics[s.value.value] = {"name": s.targets[0].id, "spec": _clause(text, section),
                                                 "about": _about(text)}
                    doc = []
        target = node.target if isinstance(node, ast.AnnAssign) else (
            node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else None)
        if isinstance(target, ast.Name) and target.id == "MIGRATION_MAP" and isinstance(node.value, ast.Dict):
            by_name = {v["name"]: t for t, v in topics.items()}
            for k, v in zip(node.value.keys, node.value.values):
                if isinstance(k, ast.Constant) and isinstance(v, ast.Attribute) and v.attr in by_name:
                    line = lines[k.lineno - 1]
                    note = line.split("#", 1)[1] if "#" in line else ""
                    topic = by_name[v.attr]
                    spec = _clause(note, None)
                    migration[k.value] = {"topic": topic, "spec": spec if spec and spec.startswith("OVOS-")
                                          else topics[topic]["spec"]}
    return {"topics": topics, "migration": migration}


def read(path):
    with open(path, encoding="utf-8") as f:
        return parse(f.read())


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(read(sys.argv[1]), indent=1, ensure_ascii=False))
