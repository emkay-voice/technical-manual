"""Read the Emkay family's repos and write what the code says into data/catalog.json.

    python tools/scan.py [--dir DIR] [--only NAME ...] [--local PATH ...]

Clones (or updates) every repo in sources.yaml into DIR (default
/tmp/technical-manual-repos) and reads, for each:

- pyproject.toml: name, version, description, licence, dependencies and the
  entry points that say what kind of plugin it is
- the Python code (ast): bus messages sent and listened to, with the data keys
  given, intents, dialogs spoken and settings read
- Emkay's own JavaScript (a plain search): bus messages sent and listened to
- settingsmeta.json / controlpanel.json: the settings a user can change
- locale/: the languages and the intents in each
- docs/bus.yaml: the repo's own description of its bus messages
- SPEC.md, LENDING.md and docs/*.md: contracts, shown as they are

--local reads a checkout as it is instead of cloning (for trying things out).
Nothing here imports the code it reads.
"""
import argparse
import ast
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

import yaml

try:
    import ovos_spec_tools as ost   # optional: language tags, ovos-spec-lint and expand() for locale/
    import logging
    logging.getLogger("ovos_spec_tools").setLevel(logging.ERROR)   # its notes on each template, not ours
except ImportError:
    ost = None

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib

#: the project the manual is made for: this repo (the Emkay technical manual), or another one's
#: folder in MANUAL_ROOT (OVOS Atlas keeps its sources.yaml, site.yaml and docs/ there and uses these tools)
ROOT = os.environ.get("MANUAL_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = yaml.safe_load(open(os.path.join(ROOT, "sources.yaml"), encoding="utf-8"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec  # noqa: E402  (tools/spec.py: OpenVoiceOS' message spec, read as bus.yaml)
import spectools  # noqa: E402  (tools/spectools.py: ovos-spec-tools' topics and their legacy names)

#: folders never read: tests, built and vendored code
SKIP_DIRS = {"test", "tests", "node_modules", "build", "dist", "site", ".git", "__pycache__",
             "venv", ".venv", "visage2", "vendor", "third_party",
             "tools", "scripts", "examples", "poc", "e2e"}   # build, test and CI scripts, trials – not what runs
#: a message name: dots or colons, no spaces (OVOS: "ovos.home.set", "recognizer_loop:utterance", "speak")
NAME = re.compile(r"^[A-Za-z][\w\-]*([.:][\w\-{}]+)*$")


def sh(*cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False).stdout.strip()


def org_repos(org):
    """Every repo of an org that isn't archived: (name, description, topics, default branch)."""
    out = sh("gh", "repo", "list", org, "--limit", "1000", "--json",
             "name,isArchived,description,repositoryTopics,defaultBranchRef,diskUsage")
    limit = SOURCES.get("max_mb")
    for r in json.loads(out or "[]"):
        if limit and (r.get("diskUsage") or 0) > limit * 1024:
            print(f"× {org}/{r['name']} left out: {(r['diskUsage'] or 0) // 1024} MB (max_mb: {limit})", file=sys.stderr)
            continue
        if not r["isArchived"]:
            yield {"name": r["name"], "full": f"{org}/{r['name']}", "about": r.get("description") or "",
                   "topics": sorted(t["name"] for t in (r.get("repositoryTopics") or [])),
                   "branch": (r.get("defaultBranchRef") or {}).get("name") or "main"}


def repo_info(full):
    """One repo by owner/name (the extra ones in sources.yaml)."""
    out = sh("gh", "repo", "view", full, "--json", "name,description,repositoryTopics,defaultBranchRef")
    r = json.loads(out or "{}")
    if not r:
        return None
    return {"name": r["name"], "full": full, "about": r.get("description") or "",
            "topics": sorted(t["name"] for t in (r.get("repositoryTopics") or [])),
            "branch": (r.get("defaultBranchRef") or {}).get("name") or "main"}


def fetch(full, base):
    """A shallow clone of the default branch, kept as a cache (never worked in)."""
    path = os.path.join(base, full.replace("/", "__"))
    if os.path.isdir(os.path.join(path, ".git")):
        sh("git", "fetch", "-q", "--depth", "1", "origin", cwd=path)
        sh("git", "reset", "-q", "--hard", "FETCH_HEAD", cwd=path)
        sh("git", "clean", "-qfdx", cwd=path)
    else:
        # with many at once GitHub now and then drops one: try again a little later
        for wait in (0, 5, 20):
            time.sleep(wait)
            shutil.rmtree(path, ignore_errors=True)
            sh("git", "clone", "-q", "--depth", "1", f"https://github.com/{full}.git", path)
            if os.path.isdir(os.path.join(path, ".git")):
                break
    return path


def read(path):
    try:
        return open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return ""


def walk(path, ext):
    """The files with these extensions, without tests, built or vendored code."""
    for dirpath, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for f in sorted(files):
            if f.endswith(ext) and not f.startswith("test_") and ".min." not in f:
                yield os.path.join(dirpath, f)


# ----------------------------------------------------------------------------- pyproject

#: entry point group (part of its name) -> what kind of part it is
KINDS = [
    ("skill", "skill"), ("phal", "PHAL plugin"), ("transformer.audio", "audio transformer"),
    ("audio_transformer", "audio transformer"), ("transformer.utterance", "utterance transformer"),
    ("transformer.metadata", "metadata transformer"), ("transformer.dialog", "dialog transformer"),
    ("transformer.tts", "TTS transformer"), ("tts", "TTS plugin"), ("stt", "STT plugin"),
    ("wake_word", "wake word plugin"), ("ww", "wake word plugin"), ("pipeline", "pipeline plugin"),
    ("persona", "persona"), ("solver", "solver plugin"), ("media", "media plugin"),
    ("ocp", "media plugin"), ("gui", "GUI plugin"), ("vad", "VAD plugin"), ("lang", "language plugin"),
    ("home", "home brand plugin"), ("calendar", "calendar plugin"), ("adventure", "adventure plugin"),
    ("teacher.data", "teacher data"),
]


def kind_of(groups, name):
    for group in groups or []:
        for key, kind in KINDS:
            if key in group.lower():
                return kind
    for prefix, kind in [("ovos-skill-", "skill"), ("ovos-phal-plugin-", "PHAL plugin"),
                         ("ovos-tts-plugin-", "TTS plugin"), ("ovos-stt-plugin-", "STT plugin"),
                         ("ovos-gui-", "GUI client")]:
        if name.lower().startswith(prefix):
            return kind
    return "library" if groups is not None and name.startswith("ovos-") else "app / tool"


def pyproject(path, name):
    """What pyproject.toml (or setup.py, roughly) says about the package."""
    text = read(os.path.join(path, "pyproject.toml"))
    info = {"package": None, "version": None, "summary": None, "license": None,
            "requires": [], "entry_points": {}, "python": None}
    if text:
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            data = {}
        p = data.get("project", {})
        lic = p.get("license")
        info.update(package=p.get("name"), version=p.get("version"), summary=p.get("description"),
                    license=lic.get("text") if isinstance(lic, dict) else lic,
                    requires=p.get("dependencies") or [], python=p.get("requires-python"))
        eps = dict(p.get("entry-points") or {})
        for k, v in (p.get("scripts") or {}).items():
            eps.setdefault("console_scripts", {})[k] = v
        info["entry_points"] = {g: dict(v) for g, v in eps.items()}
    else:
        setup = read(os.path.join(path, "setup.py"))
        if setup:
            m = re.search(r"name\s*=\s*['\"]([^'\"]+)", setup)
            info["package"] = m.group(1) if m else None
            for g in re.findall(r"['\"]([\w.]+)['\"]\s*:\s*\[", setup):
                if "." in g or g.startswith("opm"):
                    info["entry_points"].setdefault(g, {})
    if not info["version"]:
        info["version"] = version_py(path)
    groups = [g for g in info["entry_points"] if g != "console_scripts"]
    info["kind"] = kind_of(groups if (text or read(os.path.join(path, "setup.py"))) else None, name)
    return info


def version_py(path):
    """The version in the package's version.py (VERSION_MAJOR … or __version__), for the many OVOS packages
    whose pyproject.toml or setup.py read it from there – None when there is none."""
    files = [f for f in glob.glob(os.path.join(path, "**", "version.py"), recursive=True)
             if not any(p in f.split(os.sep) for p in ("test", "tests", "node_modules", ".git"))]
    for f in sorted(files, key=lambda f: (f.count(os.sep), f)):
        text = read(f) or ""
        m = re.search(r"^__version__\s*=\s*['\"]([^'\"]+)", text, re.M)
        if m:
            return m.group(1)
        v = {k: int(n) for k, n in re.findall(r"^VERSION_(MAJOR|MINOR|BUILD|ALPHA)\s*=\s*(\d+)", text, re.M)}
        if {"MAJOR", "MINOR", "BUILD"} <= v.keys():
            return f'{v["MAJOR"]}.{v["MINOR"]}.{v["BUILD"]}' + (f'a{v["ALPHA"]}' if v.get("ALPHA") else "")
    return None


# ----------------------------------------------------------------------------- Python

#: SpecMessage member name -> its topic (ovos-spec-tools' SpecMessage), filled before the repos are read
SPEC_NAMES = {}
#: a message's other name, both ways: "speak" <-> "ovos.utterance.speak" (ovos-spec-tools' MIGRATION_MAP), filled
#: with SPEC_NAMES. ovos-bus-names' both(), on_both() and add_event_both() hear a message under the two.
OTHER_NAME = {}


def both_names(vals):
    """Each name, and its other name when it has one."""
    return list(dict.fromkeys(n for v in vals for n in (v, OTHER_NAME.get(v)) if n))


def spec_member(node):
    """["ovos.utterance.speak"] for SpecMessage.SPEAK (also …SpecMessage.SPEAK and SpecMessage.SPEAK.value)."""
    if isinstance(node, ast.Attribute) and node.attr == "value" and isinstance(node.value, ast.Attribute):
        node = node.value
    if (isinstance(node, ast.Attribute) and node.attr in SPEC_NAMES
            and ast.unparse(node.value).split(".")[-1] == "SpecMessage"):
        return [SPEC_NAMES[node.attr]]
    return None


#: a call whose name has one of these sends the Message it is given (emit, wait_for_response, ask …)
SENDERS = ("emit", "send", "ask", "wait", "forward", "publish", "request", "query", "post", "reply", "response", "put")

#: one-word names that are real OVOS messages (other one-word strings are not messages)
BARE = {"speak", "complete_intent_failure", "stop"}


def good(name):
    return bool(name) and NAME.match(name) and ("." in name or ":" in name or name in BARE)


def strings(node):
    """The strings a constant holds: a str, a list/tuple/set of str, or a dict's str keys."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        out = []
        for e in node.elts:
            # [("ovos.x.get", self.handle_get), …]: the first of each pair
            if isinstance(e, ast.Tuple) and e.elts:
                e = e.elts[0]
            if isinstance(e, ast.Constant) and isinstance(e.value, str):
                out.append(e.value)
        return out or None
    if isinstance(node, ast.Dict):
        out = [k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
        return out or None
    return None


def handler_name(node):
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):            # self._safe(msg_type, self.handle_x)
        for a in node.args[::-1]:
            if isinstance(a, (ast.Attribute, ast.Name)):
                return handler_name(a)
    return None


def constants(trees):
    """Constants across the repo: NAME -> [strings] (module and class level, and
    self.NAME = … anywhere), and (message, handler) pairs from lists and dicts
    of handlers, so a handler's message.response() can be named."""
    out, pairs, later = {}, {}, []
    trees = list(trees)
    for tree in trees:
        bodies = [tree.body] + [n.body for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
        stmts = [s for body in bodies for s in body]
        stmts += [n for n in ast.walk(tree) if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Attribute) and ast.unparse(t).startswith("self.") for t in n.targets)]
        for stmt in stmts:
            targets, value = [], None
            if isinstance(stmt, ast.Assign):
                targets, value = stmt.targets, stmt.value
            elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                targets, value = [stmt.target], stmt.value
            vals = strings(value) if value is not None else None
            if vals is None and (isinstance(value, (ast.JoinedStr, ast.BinOp)) or
                                 isinstance(value, ast.Call) and getattr(value.func, "id", None) == "both"):
                later.append((targets, value))
            for t in targets:
                key = t.id if isinstance(t, ast.Name) else t.attr if isinstance(t, ast.Attribute) else None
                if key and vals:
                    out.setdefault(key, [])
                    out[key] += [v for v in vals if v not in out[key]]
        for n in ast.walk(tree):
            items = []
            if isinstance(n, (ast.List, ast.Tuple)):
                items = [(e.elts[0], e.elts[1]) for e in n.elts if isinstance(e, ast.Tuple) and len(e.elts) == 2]
            elif isinstance(n, ast.Dict):
                items = [(k, v) for k, v in zip(n.keys, n.values) if k is not None]
            for k, v in items:
                h = handler_name(v)
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and h:
                    pairs.setdefault(h, set()).add(k.value)
    # MISSING = f"{PIPELINE_ID}.missing": built from constants read above
    for _ in range(2):
        for targets, value in later:
            vals = PyScan("", out, {}).resolve(value)
            if vals and not any("{" in v for v in vals):
                for t in targets:
                    key = t.id if isinstance(t, ast.Name) else t.attr if isinstance(t, ast.Attribute) else None
                    if key:
                        out[key] = list(dict.fromkeys(out.get(key, []) + vals))
    return out, pairs


def data_keys(node):
    if isinstance(node, ast.Dict):
        return sorted(k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str))
    if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "dict":
        return sorted(k.arg for k in node.keywords if k.arg)
    return None


class PyScan(ast.NodeVisitor):
    """Reads one file. Findings go into the shared `found` dict."""

    def __init__(self, rel, consts, found, attrs=None, helpers=None, returns=None):
        self.rel, self.consts, self.found = rel, consts, found
        self.helpers = helpers or {}
        self.attrs = attrs or consts   # for self.X: a subclass's value in another file wins
        self.returns = returns if returns is not None else {}   # what self._x() returns (names), repo-wide
        self.scopes = [{}]      # local names -> [strings], innermost last
        self.funcs = []         # the function names we are inside
        self.classes = []       # the class names we are inside
        self.calls = []         # the calls we are inside the arguments of

    # -- resolving a name expression to the strings it can be
    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return self.consts.get(name)

    def resolve(self, node):
        """A list of possible strings, a pattern with {…} for the unknown parts, or None."""
        if node is None:
            return None
        if isinstance(node, ast.Constant):
            return [node.value] if isinstance(node.value, str) else None
        if isinstance(node, ast.Name):
            return self.lookup(node.id)
        if isinstance(node, ast.Attribute):
            return spec_member(node) or self.attrs.get(node.attr)
        if isinstance(node, ast.IfExp):
            a, b = self.resolve(node.body), self.resolve(node.orelse)
            return (a or []) + (b or []) or None
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            out = []
            for e in node.elts:
                if isinstance(e, ast.Tuple) and e.elts:      # pairs: (message, handler)
                    e = e.elts[0]
                out += self.resolve(e) or []
            return out or None
        if isinstance(node, ast.Dict):
            out = []
            for k, v in zip(node.keys, node.values):
                # {**self._kiosk_handlers(), …}: the keys of the dict unpacked
                out += (self.resolve(k) or []) if k is not None else (self.resolve(v) or [])
            return out or None
        if isinstance(node, ast.JoinedStr):
            parts = [[""]]
            for v in node.values:
                if isinstance(v, ast.Constant):
                    parts.append([str(v.value)])
                else:
                    # a value that is only ever "" is a default (teacher_id = ""), not a part of a real name
                    r = self.known(v.value)
                    parts.append(r[:60] if r else [placeholder(v.value)])
            return self.combine(parts)
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)) and len(node.generators) == 1:
            # (PREFIX + t for t in TOPICS), {t: handler for t in TOPICS}: each name, made
            gen = node.generators[0]
            vals = self.resolve(gen.iter)
            if not vals or not isinstance(gen.target, ast.Name):
                return None
            out = []
            for v in vals[:60]:
                self.scopes.append({gen.target.id: [v]})
                try:
                    out += self.resolve(node.key if isinstance(node, ast.DictComp) else node.elt) or []
                finally:
                    self.scopes.pop()
            return out or None
        if isinstance(node, ast.Call) and not node.args and isinstance(node.func, ast.Attribute) \
                and node.func.attr in self.returns:
            # self._handlers(): what that method returns (a mixin's {topic: handler} in another file)
            return self.returns[node.func.attr]
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "both" and len(node.args) == 1:
            # both("mycroft.mic.listen"): the name and its ovos.* one (ovos-bus-names)
            vals = self.resolve(node.args[0])
            return both_names(vals) if vals else None
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) in ("tuple", "list", "set", "sorted", "frozenset", "str") \
                and len(node.args) == 1:
            return self.resolve(node.args[0])
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Call) \
                and isinstance(node.value.func, ast.Attribute) and node.value.func.attr in ("split", "rsplit") \
                and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, int) \
                and all(isinstance(a, ast.Constant) for a in node.value.args):
            # t.rsplit(".", 1)[1]: the last part of a name we know
            vals = self.resolve(node.value.func.value)
            if not vals or any("{" in v for v in vals):
                return None
            args = [a.value for a in node.value.args]
            try:
                return [getattr(v, node.value.func.attr)(*args)[node.slice.value] for v in vals]
            except (IndexError, TypeError, ValueError):
                return None
        seq = (ast.Tuple, ast.List)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and (
                isinstance(node.left, seq) or isinstance(node.right, seq) or
                any(isinstance(x, ast.Call) and getattr(x.func, "id", None) in ("tuple", "list") for x in (node.left, node.right))):
            # TOPICS + tuple(…): one list after the other, not strings joined
            return (self.resolve(node.left) or []) + (self.resolve(node.right) or []) or None
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            a = self.known(node.left) or [placeholder(node.left)]
            b = self.known(node.right) or [placeholder(node.right)]
            if a[0].startswith("{") and b[0].startswith("{"):
                return None
            return self.combine([a[:60], b[:60]])
        return None

    def known(self, node):
        """resolve(), but a value that is only ever "" (a default: teacher_id = "") counts as unknown;
        "" beside other values ("" if all else ".status") stays."""
        r = self.resolve(node)
        return r if r and any(r) else None

    @staticmethod
    def combine(parts):
        out = [""]
        for p in parts:
            out = [o + x for o in out for x in p][:300]
        return out

    # -- recording
    def add(self, what, name, **extra):
        rec = {"file": self.rel, "line": extra.pop("line"), "in": self.funcs[-1] if self.funcs else None}
        rec.update({k: v for k, v in extra.items() if v})
        self.found[what].setdefault(name, []).append(rec)

    def names(self, node, line, how, what, **extra):
        """Record the names an argument can be; an argument we can't read is noted as dynamic."""
        vals = self.resolve(node)
        if vals is None:
            expr = ast.unparse(node) if node is not None else ""
            # passing on a message's own type (message.forward(message.msg_type)) is not a new message
            if not re.search(r"\.msg_type$", expr):
                self.found["dynamic"].append({"file": self.rel, "line": line, "how": how, "expr": expr[:120]})
            return []
        for v in vals:
            # {prefix}calm, or ovos.teacher.{id}.calm: every name that ends so (a teacher's page under its own prefix)
            m = re.fullmatch(r"\{[^}]*\}([A-Za-z_][\w.\-]*)", v) or re.fullmatch(r".*\}\.([A-Za-z_][\w\-]*)", v)
            if m and what == "listens":
                self.found["suffixes"].setdefault(m.group(1), []).append(
                    {"file": self.rel, "line": line, "how": how, **{k: x for k, x in extra.items() if x}})
        vals = [v for v in vals if good(v)]
        for v in vals:
            self.add(what, v, line=line, how=how, **extra)
        return vals

    # -- scopes
    def visit_FunctionDef(self, node):
        self.funcs.append(node.name)
        # a parameter hides a constant of the same name (def _emit(self, name): PREFIX + name)
        a = node.args
        self.scopes.append({p.arg: None for p in a.posonlyargs + a.args + a.kwonlyargs})
        for dec in node.decorator_list:
            self.decorator(dec)
        for stmt in node.body:
            self.visit(stmt)
        self.scopes.pop()
        self.funcs.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Assign(self, node):
        # on = self.bus.on: a call to on(...) later is a listener
        v = node.value
        if isinstance(v, ast.Attribute) and v.attr in ("on", "once") and "bus" in ast.unparse(v.value):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    self.scopes[-1]["\0alias:" + t.id] = True
        vals = self.resolve(node.value)
        for t in node.targets:
            if isinstance(t, ast.Name) and vals and len(self.scopes) > 1:
                self.scopes[-1][t.id] = vals
        self.generic_visit(node)

    def visit_ClassDef(self, node):
        self.classes.append(node.name)
        self.generic_visit(node)
        self.classes.pop()

    def visit_Match(self, node):
        """match msg_type: case "speak": … – the cases are messages heard (as JS' case "x.y":)."""
        subject = ast.unparse(node.subject)
        if re.search(r"(^|[._])(msg_type|message_type|type)$", subject):
            for case in node.cases:
                pats = case.pattern.patterns if isinstance(case.pattern, ast.MatchOr) else [case.pattern]
                for pat in pats:
                    if isinstance(pat, ast.MatchValue):
                        self.names(pat.value, pat.value.lineno, "match", "listens",
                                   handler=self.funcs[-1] if self.funcs else None)
        self.generic_visit(node)

    def device_bus(self, recv):
        """A device object that is one device's bus (ha-ovos-integration's OvosDevice): device.send(type, data)."""
        last = recv.split(".")[-1].lower()
        return last == "device" or (recv == "self" and bool(self.classes) and self.classes[-1].endswith("Device"))

    def visit_For(self, node):
        it = node.iter
        # for k, v in X.items(): k is X's keys
        if isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute) and it.func.attr in ("items", "keys"):
            vals = self.resolve(it.func.value)
            tgt = node.target.elts[0] if isinstance(node.target, ast.Tuple) and node.target.elts else node.target
        else:
            vals = self.resolve(it)
            tgt = node.target
            # for topic, handler in self.handlers: topic is each pair's first
            if isinstance(tgt, ast.Tuple) and tgt.elts:
                tgt = tgt.elts[0]
        if isinstance(tgt, ast.Name) and vals:
            self.scopes[-1][tgt.id] = vals
        self.generic_visit(node)

    # -- intents from decorators
    def decorator(self, dec):
        if not isinstance(dec, ast.Call):
            return
        fname = getattr(dec.func, "id", None) or getattr(dec.func, "attr", None)
        if fname in ("intent_handler", "intent_file_handler") and dec.args:
            arg = dec.args[0]
            # @intent_handler(IntentBuilder("x").require(...))
            while isinstance(arg, ast.Call) and isinstance(arg.func, ast.Attribute):
                arg = arg.func.value
            if isinstance(arg, ast.Call) and getattr(arg.func, "id", None) == "IntentBuilder" and arg.args:
                arg = arg.args[0]
            for v in self.resolve(arg) or []:
                self.found["intents"].setdefault(v, []).append({"file": self.rel, "line": dec.lineno,
                                                                 "handler": self.funcs[-1] if self.funcs else None})
        self.visit(dec)

    # -- calls: the bus, dialogs and settings
    def visit_Call(self, node):
        f = node.func
        fname = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
        recv = ast.unparse(f.value) if isinstance(f, ast.Attribute) else ""
        args, kw = node.args, {k.arg: k.value for k in node.keywords if k.arg}
        line = node.lineno
        first = args[0] if args else kw.get("msg_type")

        outer = (self.calls[-1] or "").lower() if self.calls else ""
        # Message(...) handed straight to a handler (self.handle_set(Message(…))) is never on the bus
        handed = outer and outer != "message" and not any(w in outer for w in SENDERS)
        if fname == "Message" and first is not None and not handed:
            data = args[1] if len(args) > 1 else kw.get("data")
            self.names(first, line, "Message", "emits", data=data_keys(data))
        elif fname == "send" and "bus" in recv and first is not None:
            # a bus wrapper's send(type, data) (Emkay Terminal's host.bus())
            data = args[1] if len(args) > 1 else kw.get("data")
            self.names(first, line, "bus.send", "emits", data=data_keys(data))
        elif fname in ("send", "request") and first is not None and self.device_bus(recv):
            data = args[1] if len(args) > 1 else kw.get("data")
            self.names(first, line, "device.send", "emits", data=data_keys(data))
        elif fname == "listen" and first is not None and self.device_bus(recv):
            handler = args[1] if len(args) > 1 else None
            self.names(first, line, "device.listen", "listens", handler=self.handler(handler))
        elif fname in ("forward", "reply") and first is not None:
            data = args[1] if len(args) > 1 else kw.get("data")
            self.names(first, line, fname, "emits", data=data_keys(data))
        elif fname == "response" and self.funcs:
            data = args[0] if args else kw.get("data")
            self.found["responses"].append({"file": self.rel, "line": line, "func": self.funcs[-1],
                                            "data": data_keys(data)})
        elif fname == "add_event" and first is not None:
            handler = args[1] if len(args) > 1 else kw.get("handler")
            self.names(first, line, "add_event", "listens", handler=self.handler(handler))
        elif fname in ("on_both", "add_event_both") and len(args) > 1:
            # ovos-bus-names' on_both(bus, name, handler) and add_event_both(skill, name, handler)
            handler = self.handler(args[2]) if len(args) > 2 else None
            for v in self.names(args[1], line, fname, "listens", handler=handler):
                if v in OTHER_NAME:
                    self.add("listens", OTHER_NAME[v], line=line, how=fname, handler=handler)
        elif fname == "update" and recv.split(".")[-1] == "HANDLERS" and first is not None:
            # devicepanel.HANDLERS.update({"ovos.emkay_device.dev.on": dev_on, …}): a page's messages, answered
            # by the page's own server (emkay-bootable)
            self.names(first, line, "HANDLERS", "listens")
        elif fname == "play_audio" and self.classes and "self" in recv.split("."):
            # ovos-workshop's OVOSSkill.play_audio(file, instant=…) sends one of these for the skill
            self.found["implied"].append("mycroft.audio.play_sound" if "instant" in kw else "mycroft.audio.queue")
        elif fname in ("on", "once") and first is not None and (
                "bus" in recv or (isinstance(f, ast.Name) and self.lookup("\0alias:" + f.id))):
            handler = args[1] if len(args) > 1 else None
            self.names(first, line, f"bus.{fname}", "listens", handler=self.handler(handler))
        elif fname == "wait_for_response":
            reply = args[1] if len(args) > 1 else kw.get("reply_type")
            if reply is not None:
                self.names(reply, line, "wait_for_response", "listens")
            elif args and isinstance(args[0], ast.Call) and getattr(args[0].func, "id", None) == "Message":
                for v in self.resolve(args[0].args[0]) if args[0].args else []:
                    if good(v):
                        self.add("listens", v + ".response", line=line, how="wait_for_response")
        elif fname == "wait_for_message" and first is not None:
            self.names(first, line, "wait_for_message", "listens")
        elif fname in ("speak_dialog", "ask_yesno", "get_response", "ask_selection") and args:
            for v in self.resolve(args[0]) or []:
                self.found["dialogs"].setdefault(v, 0)
                self.found["dialogs"][v] += 1
        elif fname in ("register_intent", "register_intent_file") and args:
            arg = args[0]
            while isinstance(arg, ast.Call) and isinstance(arg.func, ast.Attribute):
                arg = arg.func.value
            if isinstance(arg, ast.Call) and getattr(arg.func, "id", None) == "IntentBuilder" and arg.args:
                arg = arg.args[0]
            for v in self.resolve(arg) or []:
                self.found["intents"].setdefault(v, []).append({"file": self.rel, "line": line})
        elif fname in self.helpers and args:
            # self._ask("ovos.lists.get", …): a helper that sends or hears the message it is given
            # ask("skillmanager.list", answer="mycroft.skills.list"): the answer has a name of its own
            named = [v for k in node.keywords if k.arg in ("answer", "reply_type")
                     for v in self.resolve(k.value) or [] if good(v)]
            for i, what, waits in self.helpers[fname]:
                if i < len(args) and isinstance(args[i], (ast.Constant, ast.JoinedStr, ast.Name, ast.Attribute)):
                    vals = self.resolve(args[i]) or []
                    for v in vals:
                        if good(v):
                            self.add(what, v, line=line, how=f"via {fname}()")
                            for w in (named or [v + ".response"]) if waits else []:
                                self.add("listens", w, line=line, how=f"via {fname}()")
        elif fname == "get" and recv.endswith("settings") and args:
            for v in self.resolve(args[0]) or []:
                self.found["settings_read"].setdefault(v, {"file": self.rel, "line": line})
        self.visit(node.func)
        self.calls.append(fname)
        for a in list(node.args) + [k.value for k in node.keywords]:
            self.visit(a)
        self.calls.pop()

    def visit_Subscript(self, node):
        if ast.unparse(node.value).endswith("self.settings"):
            for v in self.resolve(node.slice) or []:
                self.found["settings_read"].setdefault(v, {"file": self.rel, "line": node.lineno})
        self.generic_visit(node)

    @staticmethod
    def handler(node):
        return "lambda" if isinstance(node, ast.Lambda) else handler_name(node)


def placeholder(node):
    """An unknown part of a name: {teacher_id} for self.teacher_id – one part, no dots, so a
    documented ovos.teacher.{id}.calm matches it."""
    text = re.sub(r"^self\.", "", ast.unparse(node))
    return "{" + (re.sub(r"\W+", "_", text).strip("_") or "x") + "}"


def helpers(trees):
    """Functions that send or hear a message named by one of their parameters:
    name -> [(argument index at the call, "emits" | "listens", waits for .response)]."""
    out = {}
    for tree in trees:
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            params = [a.arg for a in fn.args.args]
            shift = 1 if params[:1] in (["self"], ["cls"]) else 0
            waits = any(isinstance(n, ast.Call) and getattr(n.func, "attr", None) == "wait_for_response"
                        for n in ast.walk(fn))
            for n in ast.walk(fn):
                if not (isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Name)
                        and n.args[0].id in params):
                    continue
                name = getattr(n.func, "id", None) or getattr(n.func, "attr", None)
                kind = ("emits" if name in ("Message", "forward", "reply") else
                        "listens" if name in ("on", "once", "add_event", "wait_for_message") else None)
                if kind:
                    i = params.index(n.args[0].id) - shift
                    if i >= 0:
                        out.setdefault(fn.name, []).append((i, kind, waits and kind == "emits"))
    return out


def imports(f, tree, per_file):
    """The constants a file imports from another file of the repo: {name here: [strings]}."""
    out = {}
    for n in ast.walk(tree):
        if not isinstance(n, ast.ImportFrom):
            continue
        parts = (n.module or "").split(".") if n.module else []
        if n.level:
            base = os.path.dirname(f)
            for _ in range(n.level - 1):
                base = os.path.dirname(base)
            stem = os.path.join(base, *parts)
            files = [g for g in (stem + ".py", os.path.join(stem, "__init__.py")) if g in per_file]
        else:
            tail = os.sep + os.path.join(*parts)
            files = [g for g in per_file if g.endswith((tail + ".py", tail + os.sep + "__init__.py"))]
        if len(files) != 1:       # not the repo's own, or more than one it could be
            continue
        for a in n.names:
            if a.name in per_file[files[0]]:
                out[a.asname or a.name] = per_file[files[0]][a.name]
    return out


def scan_python(path):
    found = {"emits": {}, "listens": {}, "dynamic": [], "intents": {}, "dialogs": {},
             "settings_read": {}, "responses": [], "suffixes": {}, "func_docs": {}, "msg_handlers": {},
             "prefixes": [], "implied": []}
    files = list(walk(path, ".py"))
    trees = []
    for f in files:
        try:
            trees.append((f, ast.parse(read(f) or "", filename=f)))
        except (SyntaxError, ValueError):
            continue
    consts, pairs = constants(t for _, t in trees)
    for _, tree in trees:
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(n)
                if doc:
                    first = re.split(r"(?<=[.!?])\s|\n\s*\n", doc.strip(), maxsplit=1)[0]
                    found["func_docs"].setdefault(n.name, " ".join(first.split()))
    per_file = {f: constants([tree])[0] for f, tree in trees}
    helps = helpers(t for _, t in trees)
    # from emkay_privacy import PREFIX: the PREFIX of that file, not every PREFIX in the repo
    imported = {f: imports(f, tree, per_file) for f, tree in trees}

    def file_attrs(f):
        # a module constant defined in this file wins over one of the same name elsewhere;
        # self.X set here and in another file (a subclass's BUS = "ludo") takes the other file's
        local = {**imported[f], **per_file[f]}
        others = {}
        for g, c in per_file.items():
            if g != f:
                for k, v in c.items():
                    others.setdefault(k, []).extend(x for x in v if x not in others.get(k, []))
        return {**consts, **local}, {**consts, **local, **{k: v for k, v in others.items() if k in local}}

    # what methods return, when it is names (def _kiosk_handlers(self): return {t: … for t in TOPICS}),
    # so self._handlers() can be read wherever it is called; a few rounds, as one may use another
    returns = {}
    for _ in range(3):
        for f, tree in trees:
            mine, attrs = file_attrs(f)
            ps = PyScan(os.path.relpath(f, path), mine, {k: type(v)() for k, v in found.items()}, attrs, helps, returns)
            for fn in ast.walk(tree):
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.body \
                        and isinstance(fn.body[-1], ast.Return) and fn.body[-1].value is not None:
                    # the function's own names first (topics = TOPICS + tuple(…); return {t: … for t in topics})
                    ps.scopes.append({})
                    for stmt in fn.body[:-1]:
                        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                            got = ps.resolve(stmt.value)
                            if got:
                                ps.scopes[-1][stmt.targets[0].id] = got
                    v = ps.resolve(fn.body[-1].value)
                    ps.scopes.pop()
                    if v:
                        returns[fn.name] = sorted(set(returns.get(fn.name, [])) | set(v))
    for f, tree in trees:
        mine, attrs = file_attrs(f)
        PyScan(os.path.relpath(f, path), mine, found, attrs, helps, returns).visit(tree)
    # message.response() inside a handler answers the message(s) that handler listens to
    # pairs whose first is a whole message name ("ovos.home.get"), not a part ("stop" in a loop)
    pairs = {h: {m for m in msgs if good(m) and ("." in m or ":" in m)} for h, msgs in pairs.items()}
    # ("available.get", handler) in a loop with BUS + name: the whole name that is heard, not the end of it
    whole = {m: [x for x in found["listens"] if x.endswith("." + m)] if m not in found["listens"] else []
             for msgs in pairs.values() for m in msgs}
    pairs = {h: {x for m in msgs for x in whole[m] or [m]} for h, msgs in pairs.items()}
    handlers = {h: set(msgs) for h, msgs in pairs.items()}
    defined = {os.path.relpath(f, path): {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
               for f, tree in trees}
    near = {}       # (file, handler): two files may each have a said() or an answer()
    found["msg_handlers"] = {}
    for h, msgs in pairs.items():
        for m in msgs:
            found["msg_handlers"].setdefault(m, []).append(h)
    for msg, recs in found["listens"].items():
        for r in recs:
            if r.get("handler"):
                handlers.setdefault(r["handler"], set()).add(msg)
                near.setdefault((r["file"], r["handler"]), set()).add(msg)
    for r in found.pop("responses"):
        msgs = near.get((r["file"], r["func"]))
        if not msgs:
            # listened to in another file (a mixin's handler) – not what another file's own said() hears
            own = {m for (f, h), ms in near.items() if h == r["func"] and h in defined.get(f, ()) for m in ms}
            msgs = handlers.get(r["func"], set()) - (own if r["func"] in defined.get(r["file"], ()) else set())
        for msg in sorted(m for m in msgs if not m.endswith(".response")):     # an answer isn't answered
            rec = {"file": r["file"], "line": r["line"], "how": "response"}
            if r["data"]:
                rec["data"] = r["data"]
            found["emits"].setdefault(msg + ".response", []).append(rec)
    return found, len(files)


# ----------------------------------------------------------------------------- JavaScript

JS_EMIT = re.compile(r"""\b(?:emit|send|busSend|sendBus|publish)\(\s*['"]([^'"\s]+)['"]""")
JS_LISTEN = re.compile(r"""\b(?:on|once|onBus|busOn|subscribe|addBusListener)\(\s*['"]([^'"\s]+)['"]""")
#: `case "ovos.kiosk.status":` in a switch over a bus message's type (Emkay's app.js)
JS_CASE = re.compile(r"""\bcase\s+['"]([^'"\s]+)['"]\s*:""")
#: `m.type === "question:action"`, `topic === "ovos.local_only.changed"`: a message's type compared where it is heard
JS_COMPARE = re.compile(r"""\b(?:type|topic)\s*===?\s*['"]([^'"\s]+)['"]""")


#: a string that is the start of message names ("ovos.screen.settings."): code that dispatches on it
#: (topic.startswith(PREFIX), handlers[PREFIX + "get"]) hears every name under it
PREFIX_RE = re.compile(r"""["']((?:ovos|mycroft|emkay|system|gui|hive)[\w-]*(?:\.[\w-]+)+\.)["']""")


def scan_prefixes(path, found):
    for f in list(walk(path, ".py")) + list(walk(path, (".js", ".mjs", ".ts"))):
        if f.endswith(".d.ts") or os.path.getsize(f) > 400_000:
            continue
        for m in PREFIX_RE.finditer(read(f) or ""):
            if m.group(1) not in found["prefixes"]:
                found["prefixes"].append(m.group(1))


def scan_js(path, found):
    n = 0
    for f in walk(path, (".js", ".mjs", ".ts")):
        if f.endswith(".d.ts"):
            continue
        if os.path.getsize(f) > 400_000:       # built bundles
            continue
        n += 1
        rel = os.path.relpath(f, path)
        for i, line in enumerate(read(f).splitlines(), 1):
            if line.lstrip().startswith(("//", "/*", "*")):      # a comment: an example, not code
                continue
            for m in JS_EMIT.finditer(line):
                if good(m.group(1)):
                    found["emits"].setdefault(m.group(1), []).append({"file": rel, "line": i, "how": "js"})
            for m in list(JS_LISTEN.finditer(line)) + list(JS_CASE.finditer(line)) + list(JS_COMPARE.finditer(line)):
                if good(m.group(1)):
                    found["listens"].setdefault(m.group(1), []).append({"file": rel, "line": i, "how": "js"})
    return n


# ----------------------------------------------------------------------------- settings

def files_named(path, name):
    return [f for f in glob.glob(os.path.join(path, "**", name), recursive=True)
            if not set(os.path.relpath(f, path).split(os.sep)) & SKIP_DIRS]


def controlpanel(path):
    """The control-panel page (controlpanel.json, its English texts beside it in locale/en-US):
    its form fields, and the bus messages the page sends."""
    fields, sends = [], {}
    for f in files_named(path, "controlpanel.json"):
        if os.sep + "locale" + os.sep in f:
            continue
        try:
            page = json.loads(read(f))
        except ValueError:
            continue
        texts = {}
        for loc in glob.glob(os.path.join(os.path.dirname(f), "**", "locale", "en-*", "controlpanel.json"),
                             recursive=True) + glob.glob(os.path.join(path, "**", "locale", "en-*", "controlpanel.json"),
                                                         recursive=True):
            try:
                texts.update(json.loads(read(loc)))
            except ValueError:
                pass

        def text(v):
            if isinstance(v, dict):
                return v.get("label") or texts.get(v.get("key"), v.get("key"))
            return texts.get(v, v) if isinstance(v, str) else v

        def walk_page(node, save=None):
            if isinstance(node, dict):
                save = node.get("save", save)
                for k in ("query", "send"):
                    v = node.get(k)
                    if isinstance(v, str) and good(v):
                        sends.setdefault(v, {"how": k, "file": os.path.relpath(f, path)})
                if isinstance(node.get("fields"), list):
                    for fl in node["fields"]:
                        if isinstance(fl, dict) and fl.get("name"):
                            fields.append({
                                "name": fl["name"], "type": fl.get("type", "text"),
                                "default": fl.get("default", fl.get("value")),
                                "label": text(fl.get("label")), "hint": text(fl.get("hint")),
                                "options": [o.get("value") for o in fl.get("options", []) if isinstance(o, dict)],
                                "where": "skill settings" if (save or {}).get("settings") else
                                         ("mycroft.conf " + str((save or {}).get("config")) if (save or {}).get("config")
                                          else json.dumps(save) if save else None),
                                "source": "controlpanel.json"})
                for v in node.values():
                    walk_page(v, save)
            elif isinstance(node, list):
                for v in node:
                    walk_page(v, save)
        walk_page(page)
    return fields, sends


def settingsmeta(path):
    out = []
    for f in files_named(path, "settingsmeta.json") + files_named(path, "settingsmeta.yaml"):
        try:
            data = json.loads(read(f)) if f.endswith(".json") else yaml.safe_load(read(f))
        except Exception:
            continue
        for sec in ((data or {}).get("skillMetadata") or {}).get("sections", []):
            for fl in sec.get("fields", []):
                if fl.get("name"):
                    out.append({"name": fl["name"], "type": fl.get("type", "text"), "default": fl.get("value"),
                                "label": fl.get("label"), "options": [o.split("|")[-1] for o in
                                                                       str(fl.get("options", "")).split(";") if o],
                                "where": "skill settings", "source": "settingsmeta"})
    return out


# ----------------------------------------------------------------------------- locale, docs, icon

def lang_tag(d):
    """en-us, en_US, EN-us -> en-US (BCP-47 as OVOS writes it): ovos-spec-tools' standardize_lang when it is
    installed, otherwise the same casing by hand."""
    if ost is not None:
        try:
            return ost.standardize_lang(d)
        except Exception:
            pass
    parts = re.split(r"[-_]", d)
    return "-".join([parts[0].lower()] + [p.title() if len(p) == 4 else p.upper() for p in parts[1:]])


#: how much of each English intent's templates the atlas keeps, for its simulation to compare a sentence with
TEMPLATE_CHARS = 12000
#: … and of each intent's templates in every other language, for following a sentence in that language
LANG_TEMPLATE_CHARS = 5000


def samples(f):
    """How many sentences an .intent file's templates expand to (ovos-spec-tools' expand); None without it."""
    if ost is None:
        return None
    import logging
    import warnings
    n = 0
    quiet = logging.getLogger("ovos_spec_tools")
    level, quiet.level = quiet.level, logging.ERROR
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for line in (read(f) or "").splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    try:
                        n += len(ost.expand(line))
                    except Exception:
                        return None
    finally:
        quiet.level = level
    return n


def lint(path, loc):
    """ovos-spec-lint's findings for a locale/ folder: {"errors": [...], "warnings": [...]} (paths from the repo)."""
    if ost is None:
        return None
    try:
        from ovos_spec_tools.lint import lint_locale
        found = lint_locale(loc)
    except Exception as e:
        return {"errors": [f"{os.path.relpath(loc, path)}: ovos-spec-lint stopped: {e!r}"], "warnings": []}
    out = {"errors": [], "warnings": []}
    for x in found:
        where = os.path.relpath(x.path, path) if os.path.isabs(str(x.path)) else str(x.path)
        where += f":{x.line}" if x.line else ""
        out["errors" if x.severity == "error" else "warnings"].append(f"{where}: {x.message}")
    return out


def locale(path):
    langs, intents, vocs, dialogs = set(), {}, set(), set()
    examples, counts, templates, findings = [], {}, {}, {"errors": [], "warnings": []}
    by_lang = {}
    for loc in files_named(path, "locale"):
        if not os.path.isdir(loc):
            continue
        found = lint(path, loc)
        if found:
            for k in findings:
                findings[k] += found[k]
        for d in sorted(os.listdir(loc)):
            full = os.path.join(loc, d)
            if not os.path.isdir(full) or not re.fullmatch(r"[a-z]{2,3}(-[a-zA-Z]{2,4})?", d):
                continue
            code = lang_tag(d)        # en-us and en-US are one language
            langs.add(code)
            for f in glob.glob(os.path.join(full, "**", "*"), recursive=True):
                base, ext = os.path.splitext(os.path.basename(f))
                if ext == ".intent":
                    intents.setdefault(base, set()).add(code)
                    # the templates themselves, for the atlas' simulation to compare a sentence with
                    lines = [x.strip()[:200] for x in (read(f) or "").splitlines()]
                    lines = [x for x in lines if x and not x.startswith("#")]
                    if code == "en-US":
                        n = samples(f)
                        if n is not None:
                            counts[base] = counts.get(base, 0) + n
                        templates[base] = templates.get(base, []) + lines
                    else:
                        mine = by_lang.setdefault(code, {})
                        mine[base] = mine.get(base, []) + lines
                elif ext in (".voc", ".entity"):
                    vocs.add(base)
                elif ext == ".dialog":
                    dialogs.add(base)
                elif base + ext == "skill.json" and code == "en-US" and not examples:
                    # what you can say to it, in English: the store's and the manual's examples
                    try:
                        examples = [str(e) for e in (json.loads(read(f) or "{}").get("examples") or [])][:4]
                    except ValueError:
                        pass
    # at most TEMPLATE_CHARS of each intent's templates: a file that is longer gives an even spread of its lines
    def spread(lines, budget):
        if sum(len(x) for x in lines) <= budget:
            return lines
        keep = max(1, int(len(lines) * budget / sum(len(x) for x in lines)))
        return [lines[int(i * len(lines) / keep)] for i in range(keep)]
    templates = {base: spread(lines, TEMPLATE_CHARS) for base, lines in templates.items()}
    by_lang = {code: {base: spread(lines, LANG_TEMPLATE_CHARS) for base, lines in sorted(ints.items()) if lines}
               for code, ints in sorted(by_lang.items())}
    return {"languages": sorted(langs), "intent_files": {k: sorted(v) for k, v in sorted(intents.items())},
            "vocs": len(vocs), "dialogs": len(dialogs), "examples": examples, "samples": counts,
            "templates": templates, "templates_lang": by_lang,
            "lint": findings if ost is not None else None}


def busdoc(path):
    """docs/bus.yaml – the repo's own description of its bus messages, or None."""
    f = os.path.join(path, "docs", "bus.yaml")
    if not os.path.exists(f):
        return None
    try:
        data = yaml.safe_load(read(f)) or {}
    except yaml.YAMLError as e:
        return {"error": str(e).splitlines()[0]}
    return {"emits": data.get("emits") or {}, "listens": data.get("listens") or {},
            "about": data.get("about"), "note": data.get("note")}


def specs(path):
    out = []
    for name in ("SPEC.md", "LENDING.md", "PROTOCOL.md", "ARCHITECTURE.md"):
        if os.path.exists(os.path.join(path, name)):
            out.append(name)
    for f in sorted(glob.glob(os.path.join(path, "docs", "*.md"))):
        out.append(os.path.relpath(f, path))
    return out


def icon(full, path, branch):
    readme = read(os.path.join(path, "README.md"))
    m = re.search(r"<img[^>]*src=['\"]([^'\"]+)['\"]", readme.split("\n", 1)[0])
    src = m.group(1) if m else ("icon.png" if os.path.exists(os.path.join(path, "icon.png")) else None)
    if src and not re.match(r"https?:", src):
        src = f"https://raw.githubusercontent.com/{full}/{branch}/{src.lstrip('./')}"
    return src


def icon_file(path):
    """The repo's own icon file (the README header's, else icon.png), relative to the repo."""
    readme = read(os.path.join(path, "README.md"))
    m = re.search(r"<img[^>]*src=['\"]([^'\"]+)['\"]", readme.split("\n", 1)[0])
    if m:
        src = re.sub(r"^https://raw\.githubusercontent\.com/[^/]+/[^/]+/[^/]+/", "", m.group(1)).lstrip("./")
        if os.path.exists(os.path.join(path, src)):
            return src
    for name in ("icon.png", "icon.svg", "controlpanel.svg"):
        found = files_named(path, name)
        if found:
            return os.path.relpath(found[0], path)
    return None


def config_files(path):
    """mycroft.conf fragments a repo ships (Emkay's and Emkay Home's own configuration)."""
    out = []
    for f in files_named(path, "mycroft.conf") + files_named(path, "*.mycroft.conf"):
        try:
            data = json.loads(re.sub(r"^\s*//.*$", "", read(f), flags=re.M))
        except ValueError:
            continue
        out.append({"file": os.path.relpath(f, path), "data": data})
    return out


def scan(repo, path):
    rel_head = sh("git", "log", "-1", "--format=%H %cs", cwd=path).split()
    if not repo.get("branch"):
        repo = {**repo, "branch": sh("git", "rev-parse", "--abbrev-ref", "HEAD", cwd=path) or "main"}
    found, py_files = scan_python(path)
    js_files = scan_js(path, found)
    scan_prefixes(path, found)
    cp_fields, cp_sends = controlpanel(path)
    return {
        **repo,
        "commit": rel_head[0] if rel_head else None,
        "date": rel_head[1] if len(rel_head) > 1 else None,
        "pyproject": pyproject(path, repo["name"]),
        "files": {"python": py_files, "js": js_files},
        "emits": found["emits"], "listens": found["listens"], "dynamic": found["dynamic"],
        "listens_suffix": found["suffixes"],
        "prefixes": sorted(found["prefixes"]),
        "implied": sorted(set(found["implied"])),
        "intents": found["intents"], "dialogs_spoken": sorted(found["dialogs"]),
        "settings_read": found["settings_read"],
        "settings": cp_fields + settingsmeta(path),
        "controlpanel_sends": cp_sends,
        "locale": locale(path),
        "busdoc": busdoc(path),
        "specs": specs(path),
        "icon": icon_file(path),
        "config": config_files(path),
        "readme_first": re.sub(r"<[^>]+>", "", read(os.path.join(path, "README.md")).split("\n", 1)[0]).strip("# ").strip(),
    }


def klondike_repos(url, have):
    """The repos OVOS Klondike Mercantile lists (its docs/skills.json), not archived and not read already."""
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=60) as f:
            items = json.load(f)
    except (OSError, ValueError) as e:
        print(f"Klondike's list can't be read: {e}", file=sys.stderr)
        return []
    out, seen = [], set(have)
    for x in items:
        src = (x.get("source") or "").rstrip("/")
        if x.get("archived") or "github.com/" not in src:
            continue
        full = "/".join(src.split("github.com/")[1].split("/")[:2])
        if full.lower() in seen:
            continue
        seen.add(full.lower())
        out.append({"name": full.split("/")[1], "full": full, "about": x.get("description") or "",
                    "topics": sorted(x.get("tags") or []), "branch": None, "family": full.split("/")[0],
                    "klondike": x.get("id")})
    return out


def pypi_norm(pkg):
    return re.sub(r"[-_.]+", "-", (pkg or "").lower())


def pypi_ask(pkg):
    """What PyPI has of a package now: {"on", "stable", "latest", "date"}; on=False when PyPI doesn't know
    it, None when PyPI could not be asked."""
    import urllib.error
    import urllib.request
    try:
        req = urllib.request.Request(f"https://pypi.org/pypi/{pkg}/json", headers={"User-Agent": "ovos-atlas"})
        with urllib.request.urlopen(req, timeout=20) as f:
            data = json.load(f)
    except urllib.error.HTTPError as e:
        return {"on": False} if e.code == 404 else None
    except (OSError, ValueError):
        return None
    stable = data["info"]["version"]
    newest = None
    for text, files in (data.get("releases") or {}).items():
        if not files or all(x.get("yanked") for x in files):
            continue
        key = version_key(text)
        if key and (newest is None or key > newest[0]):
            newest = (key, text)
    files = (data.get("releases") or {}).get(stable) or []
    return {"on": True, "stable": stable, "latest": newest[1] if newest else stable,
            "date": (files[0].get("upload_time_iso_8601") or "")[:10] if files else None,
            "yanked": bool(files) and all(x.get("yanked") for x in files)}


def version_key(v):
    m = re.match(r"v?(\d+(?:\.\d+)*)(?:[-_.]?(a|b|rc|c|dev|post)[-_.]?(\d*))?$", str(v).strip().lower())
    if not m:
        return None
    rel = tuple(int(x) for x in m.group(1).split("."))[:6]
    rel += (0,) * (6 - len(rel))
    return rel + ({"dev": -1, "a": 0, "b": 1, "rc": 2, "c": 2, "post": 4}.get(m.group(2), 3), int(m.group(3) or 0))


def pypi(repos, jobs=16):
    """Each repo's package on PyPI. OVOS Klondike Mercantile asks PyPI about every package it lists every
    three hours, so its answer is taken first (one source, never two answers); PyPI itself is asked only
    about the packages Klondike doesn't list. Sets r["pypi"] = {"on", "stable", "latest", "from", …}."""
    known = {}
    url = SOURCES.get("klondike")
    if url:
        import urllib.request
        try:
            with urllib.request.urlopen(url, timeout=60) as f:
                items = json.load(f)
            for x in items:
                if x.get("package_name") and x.get("on_pypi") is not None:
                    known[pypi_norm(x["package_name"])] = {
                        "on": bool(x.get("on_pypi")), "stable": x.get("pypi_version"),
                        "latest": x.get("pypi_latest") or x.get("pypi_version"), "from": "klondike"}
        except (OSError, ValueError) as e:
            print(f"Klondike's PyPI versions can't be read: {e}", file=sys.stderr)
    ask = sorted({(r.get("pyproject") or {}).get("package") for r in repos} - {None, ""},
                 key=str.lower)
    ask = [pkg for pkg in ask if pypi_norm(pkg) not in known or not known[pypi_norm(pkg)]["on"]]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(jobs) as pool:
        for pkg, got in zip(ask, pool.map(pypi_ask, ask)):
            if got is not None:
                known[pypi_norm(pkg)] = got | {"from": "pypi"}
    for r in repos:
        pkg = (r.get("pyproject") or {}).get("package")
        if pkg and pypi_norm(pkg) in known:
            r["pypi"] = known[pypi_norm(pkg)]
    asked = sum(1 for r in repos if (r.get("pypi") or {}).get("from") == "pypi")
    print(f"PyPI: {sum(1 for r in repos if r.get('pypi'))} packages known ({asked} asked PyPI itself)", file=sys.stderr)


def sources():
    """The repos to read, from sources.yaml: whole orgs (minus skip), extra repos and Klondike's list."""
    out = []
    skip = set(SOURCES.get("skip", []))
    for org in SOURCES.get("orgs", []):
        for r in org_repos(org):
            if r["name"] not in skip and r["full"] not in skip:
                r["family"] = org
                out.append(r)
    for extra in SOURCES.get("extra", []):
        r = repo_info(extra["repo"])
        if r:
            r["family"] = "extra"
            r["why"] = extra.get("why")
            out.append(r)
    if SOURCES.get("klondike"):
        have = {r["full"].lower() for r in out}
        out += [r for r in klondike_repos(SOURCES["klondike"], have) if r["full"] not in skip]
    # two owners' repos of one name: the later ones get owner--name, so every page has its own name
    names = {}
    for r in out:
        if r["name"].lower() in names:
            r["name"] = f'{r["full"].split("/")[0]}--{r["name"]}'
        names[r["name"].lower()] = r
    return out


def message_spec(repos, base):
    """OpenVoiceOS' message spec (sources.yaml: spec), read page by page as bus.yaml: a repo with a page
    gets it as its description when it has no docs/bus.yaml of its own (its own wins, message by message).
    Returns {page: doc} for every page, so a message any page describes has a description."""
    conf = SOURCES.get("spec")
    if not conf:
        return {}
    path = fetch(conf["repo"], base)
    pages = {}
    for f in sorted(glob.glob(os.path.join(path, "docs", "*.md"))):
        doc = spec.parse(f)
        if doc["emits"] or doc["listens"]:
            pages[os.path.basename(f)] = doc
    by_name = {r["name"]: r for r in repos}
    for page, repo in (conf.get("pages") or {}).items():
        r = by_name.get(repo)
        if not r or page not in pages:
            continue
        own = r.get("busdoc") if r.get("busdoc") and not r["busdoc"].get("error") else None
        doc = {side: {**pages[page][side], **((own or {}).get(side) or {})} for side in ("emits", "listens")}
        r["busdoc"] = {**(own or {}), **doc}
        r["busdoc_from"] = {"page": page, "url": f'{conf.get("site", "")}{page[:-3]}/', "own": bool(own)}
    return pages


LOCALIZE_REPOS = "https://openvoiceos.github.io/ovos-localize/data/repos.json"


def localize_repos():
    """owner/repo (lower case) -> {"id", "languages"} for every repo on OVOS Localize; {} when it can't be read."""
    import urllib.request
    try:
        with urllib.request.urlopen(LOCALIZE_REPOS, timeout=30) as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        print(f"OVOS Localize's list can't be read: {e}", file=sys.stderr)
        return {}
    return {str(x["repo"]).lower(): {"id": x["id"], "languages": x.get("languages") or []}
            for x in data if isinstance(x, dict) and x.get("repo") and x.get("id")}


def channels():
    """OpenVoiceOS' release channels (sources.yaml: channels): {channel: {package (normalised): its version
    range}} from each channel's constraints file – what an install on that channel gets."""
    conf = SOURCES.get("channels")
    if not conf:
        return {}
    import urllib.request
    out = {}
    for name in conf.get("names") or ["stable", "testing", "alpha"]:
        url = conf["url"].format(channel=name)
        try:
            with urllib.request.urlopen(url, timeout=30) as f:
                text = f.read().decode("utf-8", "replace")
        except OSError as e:
            print(f"the {name} channel's constraints can't be read: {e}", file=sys.stderr)
            continue
        pins = {}
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            m = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*(.*)", line)
            if m:
                pins[re.sub(r"[-_.]+", "-", m.group(1).lower())] = m.group(3).strip() or "any version"
        out[name] = {"url": url, "pins": pins}
        if conf.get("pipeline"):
            try:
                with urllib.request.urlopen(conf["pipeline"].format(channel=name), timeout=30) as f:
                    out[name]["pipeline"] = (json.load(f).get("intents") or {}).get("pipeline") or []
            except (OSError, ValueError) as e:
                print(f"the {name} channel's pipeline can't be read: {e}", file=sys.stderr)
    return out


def spec_topics(base):
    """ovos-spec-tools' topics and legacy names (tools/spectools.py), from the installed package when there is
    one, otherwise from a clone of OpenVoiceOS/ovos-spec-tools. Sets SPEC_NAMES."""
    import importlib.util
    found = importlib.util.find_spec("ovos_spec_tools")
    path = os.path.join(os.path.dirname(found.origin), "messages.py") if found and found.origin else None
    if not path or not os.path.isfile(path):
        path = os.path.join(fetch(SOURCES.get("spectools", "OpenVoiceOS/ovos-spec-tools"), base),
                            "ovos_spec_tools", "messages.py")
    try:
        data = spectools.read(path)
    except (OSError, SyntaxError) as e:
        print(f"ovos-spec-tools' topics can't be read: {e!r}", file=sys.stderr)
        return {}
    SPEC_NAMES.update({v["name"]: k for k, v in data["topics"].items()})
    for old, v in data["migration"].items():
        OTHER_NAME.update({old: v["topic"], v["topic"]: old})
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="/tmp/technical-manual-repos")
    ap.add_argument("--only", nargs="*", help="only these repo names")
    ap.add_argument("--local", nargs="*", help="read these checkouts as they are")
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "catalog.json"))
    ap.add_argument("--jobs", type=int, default=8, help="repos fetched at once")
    args = ap.parse_args()
    os.makedirs(args.dir, exist_ok=True)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)

    st = spec_topics(args.dir)
    repos = []
    if args.local:
        for p in args.local:
            p = os.path.abspath(os.path.expanduser(p))
            url = sh("git", "remote", "get-url", "origin", cwd=p)
            full = re.sub(r"(\.git)?$", "", url.split("github.com/")[-1]) if "github.com/" in url else os.path.basename(p)
            r = {"name": os.path.basename(p), "full": full, "about": "", "topics": [], "branch": "main",
                 "family": "extra" if not full.startswith("emkay-voice/") else "emkay-voice"}
            repos.append(scan(r, p) | {"path": p})
    else:
        from concurrent.futures import ThreadPoolExecutor
        todo = [r for r in sources() if not args.only or r["name"] in args.only]
        with ThreadPoolExecutor(args.jobs) as pool:
            paths = list(pool.map(lambda r: fetch(r["full"], args.dir), todo))
        for r, path in zip(todo, paths):
            if not os.path.isdir(os.path.join(path, ".git")):
                print("× can't be fetched:", r["full"], file=sys.stderr)
                continue
            print("·", r["full"], file=sys.stderr)
            try:
                repos.append(scan(r, path) | {"path": path})
            except Exception as e:  # one odd repo mustn't stop the rest
                print(f"× {r['full']} can't be read: {e!r}", file=sys.stderr)

    # the repos OpenVoiceOS' OVOS Localize translates (its own list): a component page links there
    on_localize = localize_repos()
    for r in repos:
        if r["full"].lower() in on_localize:
            r["localize"] = on_localize[r["full"].lower()]

    pypi(repos)
    pages = message_spec(repos, args.dir)
    catalog = {"made": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
               "repos": sorted(repos, key=lambda r: r["name"].lower())}
    if pages:
        catalog["spec"] = pages
    if st:
        catalog["spectools"] = st
    chans = channels()
    if chans:
        catalog["channels"] = chans
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=1, default=list)
    n_msgs = len({m for r in repos for m in list(r["emits"]) + list(r["listens"])})
    print(f"Read {len(repos)} repos: {n_msgs} bus messages -> {os.path.relpath(args.out)}", file=sys.stderr)


if __name__ == "__main__":
    main()
