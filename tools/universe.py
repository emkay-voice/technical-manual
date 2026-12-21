"""The universe map: every repo as a point, joined by the bus messages between them, by the services the
plugins run in, and by what they are built on – laid out once at build time, drawn in the browser.

build.py writes universe.json and puts the map on the front page when site.yaml says `universe: true`
(OVOS Atlas). The layout needs numpy.
"""
import math
import re
from collections import defaultdict

#: the families the map groups repos in, in order around the circle, with their colour
FAMILIES = [
    ("Core services", "#ffffff"),
    ("Skills", "#22a7f0"),
    ("Pipeline", "#f0b429"),
    ("OCP and media", "#e85d75"),
    ("Speech", "#3ecf8e"),
    ("PHAL and home", "#a78bfa"),
    ("Persona and solvers", "#f97316"),
    ("GUI", "#2dd4bf"),
    ("Other plugins", "#84cc16"),
    ("Libraries", "#94a3b8"),
    ("Apps and tools", "#d6dde6"),
]
FAM = {name: i for i, (name, _) in enumerate(FAMILIES)}

#: the kind of a repo -> its family
BY_KIND = {
    "skill": "Skills", "adventure plugin": "Skills", "teacher data": "Skills",
    "pipeline plugin": "Pipeline", "utterance transformer": "Pipeline", "metadata transformer": "Pipeline",
    "media plugin": "OCP and media", "OCP plugin": "OCP and media", "audio plugin": "OCP and media",
    "TTS plugin": "Speech", "STT plugin": "Speech", "wake word plugin": "Speech", "VAD plugin": "Speech",
    "audio transformer": "Speech", "dialog transformer": "Speech", "G2P plugin": "Speech",
    "PHAL plugin": "PHAL and home", "home brand plugin": "PHAL and home", "calendar plugin": "PHAL and home",
    "persona": "Persona and solvers", "solver plugin": "Persona and solvers",
    "TTS transformer": "Speech", "language plugin": "Pipeline",
    "GUI client": "GUI", "GUI plugin": "GUI", "library": "Libraries", "app / tool": "Apps and tools",
}

#: a plugin of this kind runs inside this service (the first of them that is on the map)
HOSTS = {
    "skill": ["OpenVoiceOS/ovos-core"],
    "pipeline plugin": ["OpenVoiceOS/ovos-core"],
    "utterance transformer": ["OpenVoiceOS/ovos-core"],
    "metadata transformer": ["OpenVoiceOS/ovos-core"],
    "TTS plugin": ["OpenVoiceOS/ovos-audio"],
    "dialog transformer": ["OpenVoiceOS/ovos-audio"],
    "G2P plugin": ["OpenVoiceOS/ovos-audio"],
    "media plugin": ["OpenVoiceOS/ovos-media", "OpenVoiceOS/ovos-audio"],
    "OCP plugin": ["OpenVoiceOS/ovos-ocp-pipeline-plugin", "OpenVoiceOS/ovos-core"],
    "audio plugin": ["OpenVoiceOS/ovos-audio"],
    "STT plugin": ["OpenVoiceOS/ovos-dinkum-listener"],
    "wake word plugin": ["OpenVoiceOS/ovos-dinkum-listener"],
    "VAD plugin": ["OpenVoiceOS/ovos-dinkum-listener"],
    "audio transformer": ["OpenVoiceOS/ovos-dinkum-listener"],
    "PHAL plugin": ["OpenVoiceOS/ovos-PHAL"],
    "home brand plugin": ["emkay-voice/ovos-PHAL-plugin-home", "OpenVoiceOS/ovos-PHAL"],
    "calendar plugin": ["emkay-voice/ovos-PHAL-plugin-calendar", "OpenVoiceOS/ovos-PHAL"],
    "persona": ["OpenVoiceOS/ovos-persona"],
    "solver plugin": ["OpenVoiceOS/ovos-persona"],
    "GUI client": ["OpenVoiceOS/ovos-gui"],
    "GUI plugin": ["OpenVoiceOS/ovos-gui"],
    "TTS transformer": ["OpenVoiceOS/ovos-audio"],
    "language plugin": ["OpenVoiceOS/ovos-core"],
    "adventure plugin": ["emkay-voice/ovos-skill-adventure"],
    "teacher data": ["emkay-voice/ovos-teacher-core"],
}
#: always among the hubs when they are on the map
CORE = ["OpenVoiceOS/ovos-messagebus", "OpenVoiceOS/ovos-bus-client", "OpenVoiceOS/ovos-workshop",
        "OpenVoiceOS/ovos-plugin-manager"]


def family_of(r, kind):
    name = r["name"].lower()
    if re.search(r"(^|[-_])(ocp|media|audio-plugin)([-_]|$)", name) and kind != "skill":
        return "OCP and media"
    return BY_KIND.get(kind, "Other plugins" if "plugin" in kind else "Apps and tools")


def make(fam, kind_of, panel):
    """{"families", "owners", "nodes", "edges"} for universe.json."""
    names = sorted(fam.repos)
    idx = {n: i for i, n in enumerate(names)}
    by_full = {fam.repos[n]["full"].lower(): n for n in names}

    # bus: who sends what who hears, summed per pair of repos
    bus = defaultdict(int)
    for m in list(fam.msgs):          # the lookups below may add names (a .response, a bridged name)
        senders = [s for s in fam.senders(m) if s in idx and s != panel]
        listeners = [l for l in fam.listeners(m) if l in idx and l != panel]
        if len(senders) * len(listeners) > 20000:
            continue
        for s in senders:
            for l in listeners:
                if s != l:
                    bus[(idx[s], idx[l])] += 1
    pairs = defaultdict(int)
    for (a, b), n in bus.items():
        pairs[(min(a, b), max(a, b))] += n

    hosts, runs = set(), []
    for n in names:
        kind = kind_of(fam.repos[n])
        for full in HOSTS.get(kind, []):
            host = by_full.get(full.lower())
            if host and host != n:
                runs.append((idx[n], idx[host]))
                hosts.add(host)
                break
    uses = [(idx[n], idx[d]) for n in names for d in fam.deps(fam.repos[n]) if d in idx]

    degree = defaultdict(set)
    for a, b in pairs:
        degree[a].add(b)
        degree[b].add(a)
    # the busiest libraries and services, not a skill or plugin that happens to talk a lot
    core = [i for i, n in enumerate(names) if kind_of(fam.repos[n]) in ("library", "app / tool") and len(degree[i]) >= 3]
    busiest = sorted(core, key=lambda i: -len(degree[i]))[:8]
    hubs = hosts | {by_full[c.lower()] for c in CORE if c.lower() in by_full} | {names[i] for i in busiest}

    owners = []
    nodes = []
    for n in names:
        r = fam.repos[n]
        kind = kind_of(r)
        owner = r["full"].split("/")[0]
        if owner not in owners:
            owners.append(owner)
        p = r["pyproject"] or {}
        about = (p.get("summary") or r.get("about") or "").strip()
        node = {"n": n, "k": kind, "f": FAM["Core services"] if n in hubs else FAM[family_of(r, kind)],
                "o": owners.index(owner), "h": 1 if n in hubs else 0, "d": about[:160], "b": len(degree[idx[n]]),
                "v": p.get("version") or ""}
        if p.get("package") and p["package"] != n:
            node["p"] = p["package"]      # a link's #only= may name the package instead of the repo
        chans = fam.channels_of(r) if getattr(fam, "channels", None) else {}
        if chans:
            node["c"] = chans
        nodes.append(node)
    edges = [[a, b, "b", n] for (a, b), n in sorted(pairs.items())]
    edges += [[a, b, "r", 1] for a, b in runs]
    edges += [[a, b, "u", 1] for a, b in sorted(set(uses))]
    layout(nodes, [e for e in edges if e[2] != "u" or (min(e[0], e[1]), max(e[0], e[1])) not in pairs])
    # the dependency view: what is built on what (pyproject.toml), laid out on its own – x2, y2
    used = defaultdict(int)
    for a, b in set(uses):
        used[b] += 1
    for i, x in enumerate(nodes):
        x["u"] = used[i]
    for i in sorted((i for i in used if used[i]), key=lambda i: -used[i])[:12]:
        nodes[i]["hd"] = 1
    layout(nodes, [[a, b, "d", 1] for a, b in sorted(set(uses))], keys=("x2", "y2"))
    return {"families": [{"name": f, "color": c} for f, c in FAMILIES], "owners": owners,
            "channels": list(getattr(fam, "channels", None) or {}), "nodes": nodes, "edges": edges}


def layout(nodes, edges, steps=700, keys=("x", "y")):
    """A force layout in the manner of ForceAtlas2: points push each other away in proportion to how
    linked they are (so the services spread their clouds), lines pull logarithmically, and each family
    is drawn towards its own side of a circle – a service towards the families of the plugins that run in
    it. Repos with no lines at all go on a ring outside. Writes x, y (0…1000) into the nodes."""
    import numpy as np
    n = len(nodes)
    if not n:
        return
    rng = np.random.default_rng(7)
    fams = np.array([x["f"] for x in nodes])
    deg = np.zeros(n)
    for a, b, *_ in edges:
        deg[a] += 1
        deg[b] += 1
    linked = deg > 0
    k = len(FAMILIES) - 1
    angle = (fams - 1) * 2 * math.pi / k
    centre = np.stack([np.cos(angle), np.sin(angle)], 1)
    centre[fams == 0] = 0
    # a service sits towards the families of the plugins that run in it (PHAL by the PHAL plugins …)
    hosted = np.zeros((n, 2))
    count = np.zeros(n)
    for a, b, t, _ in edges:
        if t == "r" and fams[a] != 0:
            hosted[b] += centre[a]
            count[b] += 1
    has = (fams == 0) & (count > 0)
    centre[has] = hosted[has] / count[has][:, None] * 0.7
    pos = centre + rng.normal(0, 0.1, (n, 2))
    idx = np.where(linked)[0]
    if len(idx):
        remap = -np.ones(n, int)
        remap[idx] = np.arange(len(idx))
        p = pos[idx]
        e = np.array([(remap[a], remap[b]) for a, b, *_ in edges], int)
        strength = {"b": 1.0, "r": 3.0, "u": 0.4, "d": 1.5}
        w = np.array([strength[t] * (1 + math.log1p(c) / 2 if t == "b" else 1) for _, _, t, c in edges])
        mass = deg[idx] + 1
        goal = centre[idx] * 0.8
        temp = 0.08
        for _ in range(steps):
            d = p[:, None, :] - p[None, :, :]
            dist2 = (d ** 2).sum(-1) + 1e-4
            np.fill_diagonal(dist2, np.inf)
            move = (d * (mass[:, None] * mass[None, :] * 0.0024 / dist2)[..., None]).sum(1) / mass[:, None]
            delta = p[e[:, 1]] - p[e[:, 0]]
            dl = np.sqrt((delta ** 2).sum(1)) + 1e-9
            f = delta / dl[:, None] * (np.log1p(dl * 20) * w)[:, None] * 0.05
            pull = np.zeros_like(p)
            np.add.at(pull, e[:, 0], f)
            np.add.at(pull, e[:, 1], -f)
            move += pull / mass[:, None] * 3
            move += (goal - p) * 0.2
            length = np.sqrt((move ** 2).sum(1)) + 1e-9
            p += move / length[:, None] * np.minimum(length, temp)[:, None]
            temp = max(0.002, temp * 0.994)
        pos[idx] = p
    # the repos with no lines: a ring outside, family by family
    reach = np.sqrt((pos[idx] ** 2).sum(1)).max() if len(idx) else 1.0
    rest = sorted(np.where(~linked)[0], key=lambda i: (fams[i], nodes[i]["n"].lower()))
    for j, i in enumerate(rest):
        a = -math.pi / 2 + 2 * math.pi * j / max(1, len(rest))
        pos[i] = [reach * 1.18 * math.cos(a), reach * 1.18 * math.sin(a)]
    lo, hi = pos.min(0), pos.max(0)
    span = max(hi - lo) or 1
    pos = (pos - lo) / span * 1000
    for x, (px, py) in zip(nodes, pos):
        x[keys[0]], x[keys[1]] = round(float(px), 1), round(float(py), 1)


#: the messages a sentence's way through OpenVoiceOS goes by (OVOS-PIPELINE-1, OVOS-AUDIO-1 …)
SIM_MSGS = {
    "wake": "recognizer_loop:wakeword", "record": "recognizer_loop:record_begin",
    "utterance": "ovos.utterance.handle", "legacy_utt": "recognizer_loop:utterance",
    "matched": "ovos.intent.matched", "start": "ovos.intent.handler.start",
    "complete": "ovos.intent.handler.complete", "unmatched": "ovos.intent.unmatched",
    "failure": "complete_intent_failure", "query": "question:query",
    "speak": "ovos.utterance.speak", "legacy_speak": "speak",
    "out_start": "ovos.audio.output.started", "out_end": "ovos.audio.output.ended",
    "handled": "ovos.utterance.handled",
    "stop": "ovos.stop", "legacy_stop": "mycroft.stop",
    "ocp_query": "ovos.common_play.query", "ocp_play": "ovos.common_play.play",
}

#: sentences to try, each going its own way through OpenVoiceOS
EXAMPLES = ["what time is it", "what's the weather like tomorrow", "who is albert einstein", "play some jazz",
            "stop", "make me a sandwich"]


#: language names for the picker (the rest are shown by their code)
LANG_NAMES = {"en-US": "English", "da-DK": "Dansk", "de-DE": "Deutsch", "sv-SE": "Svenska", "sv-FI": "Svenska (Suomi)",
              "nb-NO": "Norsk bokmål", "nn-NO": "Nynorsk", "fi-FI": "Suomi", "is-IS": "Íslenska", "fo-FO": "Føroyskt",
              "nl-NL": "Nederlands", "fr-FR": "Français", "es-ES": "Español", "es-CO": "Español (Colombia)",
              "es-MX": "Español (México)", "it-IT": "Italiano", "pt-PT": "Português", "pt-BR": "Português (Brasil)",
              "pl-PL": "Polski", "cs-CZ": "Čeština", "ca-ES": "Català", "gl-ES": "Galego", "eu-ES": "Euskara",
              "hu-HU": "Magyar", "ru-RU": "Русский", "uk-UA": "Українська", "tr-TR": "Türkçe", "fa-IR": "فارسی",
              "ar-SA": "العربية", "he-IL": "עברית", "ja-JP": "日本語", "zh-CN": "中文", "ko-KR": "한국어",
              "oc-FR": "Occitan", "kab": "Taqbaylit", "an": "Aragonés", "ro-RO": "Română", "el-GR": "Ελληνικά"}

#: words a question starts with – common query takes questions. No skill's data says this, so it is a small
#: table; in a language not in it, a sentence that ends in "?" is a question.
QUESTION_WORDS = {
    "en": "who what when where why how which is are does do did can",
    "da": "hvem hvad hvornår hvor hvorfor hvordan hvilken hvilket hvilke er kan gør har vil",
    "sv": "vem vad när var varför hur vilken vilket vilka är kan gör har",
    "nb": "hvem hva når hvor hvorfor hvordan hvilken hvilket hvilke er kan gjør har",
    "nn": "kven kva når kvar kvifor korleis er kan",
    "de": "wer was wann wo warum wie welche welcher welches ist sind kann können hat gibt",
    "nl": "wie wat wanneer waar waarom hoe welke welk is zijn kan heeft",
    "fr": "qui que quoi quand où pourquoi comment quel quelle quels quelles est",
    "es": "quién quien qué que cuándo dónde por cómo cuál cuáles es son",
    "ca": "qui què quan on per com quin quina és",
    "gl": "quen que cando onde por como cal é",
    "eu": "nor zer noiz non zergatik nola zein",
    "it": "chi che cosa quando dove perché come quale quali è",
    "pt": "quem que quando onde por como qual quais é",
    "pl": "kto co kiedy gdzie dlaczego jak który która które czy",
    "cs": "kdo co kdy kde proč jak který která je",
    "fi": "kuka mikä mitä milloin missä miksi miten kuinka onko",
    "hu": "ki mi mikor hol miért hogyan melyik",
}

#: what follows "play" in a sentence the OCP plugin takes, for the stop and play checks
SPECIAL = {"stop": ("ovos-core", ("stop", "global_stop")), "ocp": ("ovos-ocp-pipeline-plugin", ("play", "play_favorites"))}


def light_words(per_intent, top=30, share=0.2):
    """The words that turn up in many intents of a language ("the", "er", "mig"): they say little about which
    skill is meant, so the word match weighs them less. Counted from the templates, not from a list."""
    seen = {}
    for lines in per_intent:
        words = set()
        for x in lines:
            x = re.sub(r"\{[^}]*\}|<[^>]*>", " ", x.lower())
            words |= set(w for w in re.split(r"[^\w']+", re.sub(r"[()\[\]|]", " ", x)) if w)
        for w in words:
            seen[w] = seen.get(w, 0) + 1
    n = max(1, len(per_intent))
    return [w for w, c in sorted(seen.items(), key=lambda x: -x[1])[:top] if c / n >= share]


def simulation(fam, data, link):
    """What the front page needs to follow a sentence through OpenVoiceOS (sim.json): the listener, the
    core, the audio service and the bus; the plugins ovos-config's mycroft.conf picks (wake word, VAD,
    STT, TTS, transformers); each channel's pipeline order; and the sentences each intent expands to.
    A simulation from what the atlas has read – no OVOS runs."""
    idx = {x["n"]: i for i, x in enumerate(data["nodes"])}
    by_full = {fam.repos[n]["full"].lower(): n for n in fam.repos}
    names = {}

    def norm(s):
        return re.sub(r"[-_.]+", "-", str(s).lower())

    # a plugin's module name -> its repo: entry points first, then the package, then the repo's name
    for n, r in sorted(fam.repos.items()):
        for g, eps in ((r["pyproject"] or {}).get("entry_points") or {}).items():
            if g != "console_scripts":
                for k in eps:
                    names.setdefault(norm(k), n)
    for n, r in sorted(fam.repos.items()):
        names.setdefault(norm((r["pyproject"] or {}).get("package") or ""), n)
    for n in sorted(fam.repos):
        names.setdefault(norm(n), n)

    def find(mod):
        if not mod:
            return None
        n = names.get(norm(mod)) or names.get(re.sub(r"-(high|medium|low)$", "", norm(mod)))
        return idx.get(n) if n else None

    def core(full):
        return idx.get(by_full.get(full.lower(), ""))

    conf = {}
    oc = fam.repos.get(by_full.get("openvoiceos/ovos-config", ""), {})
    for c in oc.get("config") or []:
        if c["file"].endswith("mycroft.conf"):
            conf = c["data"]
            break
    listener = conf.get("listener") or {}
    ww = listener.get("wake_word") or "hey_mycroft"
    ww_mod = ((conf.get("hotwords") or {}).get(ww) or {}).get("module")
    vad_mod = (listener.get("VAD") or {}).get("module")
    stt = (conf.get("stt") or {}).get("module")
    tts = (conf.get("tts") or {}).get("module")
    pipelines = {"": (conf.get("intents") or {}).get("pipeline") or []}
    for ch, info in (getattr(fam, "channels", None) or {}).items():
        if info.get("pipeline"):
            pipelines[ch] = info["pipeline"]
    skills, per_lang = [], {}
    for n, r in sorted(fam.repos.items()):
        loc = r.get("locale") or {}
        # the *-example skills are templates for newcomers, not something anyone has installed
        if (r["pyproject"] or {}).get("kind") != "skill" or n.endswith("-example"):
            continue
        owner, repo = r["full"].split("/")
        sid = f"{repo.lower()}.{owner.lower()}"
        if loc.get("templates"):
            skills.append([idx[n], sid, loc["templates"]])
        for code, ints in (loc.get("templates_lang") or {}).items():
            if ints:
                per_lang.setdefault(code, []).append([idx[n], sid, ints])
    english = sum(len(s[2]) for s in skills) or 1

    def special(code):
        out = {}
        for what, (name, intents) in SPECIAL.items():
            r = fam.repos.get(name) or {}
            loc = r.get("locale") or {}
            src = loc.get("templates") if code == "en-US" else (loc.get("templates_lang") or {}).get(code)
            out[what] = [x for i in intents for x in (src or {}).get(i, [])]
        q = QUESTION_WORDS.get(code.split("-")[0].lower())
        out["q"] = q.split() if q else []
        return out

    langs, files = [], {}
    for code, sk in sorted(per_lang.items()):
        n = sum(len(s[2]) for s in sk)
        cover = round(n / english, 2)
        langs.append({"code": code, "name": LANG_NAMES.get(code, code), "intents": n, "skills": len(sk), "cover": cover})
        files[code] = {"skills": sk, "light": light_words([v for s in sk for v in s[2].values()]), **special(code)}
    langs.sort(key=lambda x: -x["cover"])
    en = {"code": "en-US", "name": "English", "intents": english, "skills": len(skills), "cover": 1.0}
    base = {
        "listener": core("OpenVoiceOS/ovos-dinkum-listener"), "core": core("OpenVoiceOS/ovos-core"),
        "audio": core("OpenVoiceOS/ovos-audio"), "bus": core("OpenVoiceOS/ovos-messagebus"),
        "ww": [ww, find(ww_mod), ww_mod], "vad": [find(vad_mod), vad_mod],
        "stt": [find(stt), stt], "tts": [find(tts), tts],
        "utt": [[m, find(m)] for m in (conf.get("utterance_transformers") or {})],
        "dialog": [[m, find(m)] for m in (conf.get("dialog_transformers") or {})],
        "pipelines": pipelines,
        # the channels whose ovos-bus-client sends a message under both names (the bridge, build.py)
        "bridged": dict(getattr(fam, "bridged", None) or {}),
        "stages": {s: find(s) for s in sorted({s for p in pipelines.values() for s in p})},
        "msgs": {k: [m, link(m)] for k, m in SIM_MSGS.items()},
        "skills": skills,
        "light": light_words([v for s in skills for v in s[2].values()]),
        **special("en-US"),
    }
    # the languages worth picking: a fifth of the English intents or more; each its own file, fetched when picked
    base["langs"] = [en] + [l for l in langs if l["cover"] >= 0.2]
    return base, {l["code"]: files[l["code"]] for l in base["langs"][1:]}


def chips(data):
    """The family buttons above the map, with their counts."""
    count = defaultdict(int)
    for x in data["nodes"]:
        count[x["f"]] += 1
    return "".join(f'<button type="button" class="u-fam" data-f="{i}" aria-pressed="true">'
                   f'<i style="background:{f["color"]}"></i>{f["name"]} <span>{count[i]}</span></button>'
                   for i, f in enumerate(data["families"]) if count[i])


CSS = """.u-sim .sidebyside { display:grid; grid-template-columns:1fr 1fr; gap:4px 14px; margin:10px 0; padding:8px 10px;
  border:1px solid rgba(255,255,255,.14); border-radius:10px; font-size:13px; }
.u-sim .sidebyside > .meta { grid-column:1 / -1; }
.u-sim ol.cmp { margin:4px 0; padding-left:18px; } .u-sim ol.cmp li { margin:0; padding:0; border:0; cursor:default; }
.u-sim ol.cmp li.hit { color:#3fb950; font-weight:600; }
.u-sim .warnish { color:#ffb347; margin-top:4px; }
#u-lang { max-width:220px; }

.universe { margin:18px 0 26px; }
.universe:fullscreen { background:var(--bg); padding:14px; overflow:auto; }
.u-bar { display:flex; flex-wrap:wrap; gap:8px 14px; align-items:center; margin:0 0 8px; font-size:14px; color:var(--soft); }
.u-bar input[type=search], .u-bar select { background:var(--card); color:var(--ink); border:1px solid var(--line);
  border-radius:8px; padding:5px 9px; font:inherit; }
.u-bar input[type=search] { min-width:220px; }
.u-simbar select { background:var(--card); color:var(--ink); border:1px solid var(--line); border-radius:8px; padding:7px 9px; font:inherit; }
.u-bar label { white-space:nowrap; cursor:pointer; }
.u-bar button, .u-fam { background:var(--card); color:var(--soft); border:1px solid var(--line); border-radius:999px;
  padding:3px 11px; font:inherit; font-size:13px; cursor:pointer; }
.u-bar button:hover, .u-fam:hover { border-color:var(--accent); color:var(--ink); }
.u-fams { display:flex; flex-wrap:wrap; gap:6px; margin:0 0 10px; }
.u-fam i { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px; vertical-align:0; }
.u-fam span { color:var(--muted); }
.u-fam[aria-pressed=false] { opacity:.38; }
.u-mode { display:inline-flex; border:1px solid var(--line); border-radius:999px; overflow:hidden; }
.u-bar .u-mode button { border:0; border-radius:0; padding:4px 13px; }
.u-bar .u-mode button[aria-pressed=true] { background:var(--accent); color:#05070a; }
.u-says { margin:6px 0 0; }
.u-simbar { display:flex; flex-wrap:wrap; gap:8px 12px; align-items:center; margin:0 0 10px; font-size:14px; }
.u-simbar input { flex:1; min-width:240px; background:var(--card); color:var(--ink); border:1px solid var(--line);
  border-radius:8px; padding:7px 11px; font:inherit; font-size:15px; }
.u-examples { display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin:-2px 0 10px; font-size:13px; color:var(--muted); }
.u-examples button { background:var(--card); color:var(--soft); border:1px solid var(--line); border-radius:999px; padding:2px 11px;
  font:inherit; cursor:pointer; } .u-examples button:hover { border-color:#ffb347; color:var(--ink); }
.u-simbar button { background:var(--accent); color:#05070a; border:0; border-radius:999px; padding:6px 15px; font:inherit;
  font-weight:600; cursor:pointer; }
.u-sim { position:absolute; top:10px; left:10px; width:min(360px, 74%); max-height:calc(100% - 20px); overflow:auto;
  background:rgba(20,27,36,.97); border:1px solid var(--line); border-radius:10px; padding:12px 14px; font-size:13.5px; }
.u-sim h3 { margin:0 26px 2px 0; font-size:15px; } .u-sim .u-close { position:absolute; top:6px; right:8px; background:none;
  border:none; color:var(--muted); font-size:18px; cursor:pointer; }
.u-sim .ctl { display:flex; gap:6px; margin:8px 0; } .u-sim .ctl button { background:var(--bg); color:var(--soft);
  border:1px solid var(--line); border-radius:8px; padding:2px 10px; cursor:pointer; font:inherit; }
.u-sim ol { margin:6px 0 0; padding-left:20px; } .u-sim li { margin:0 0 8px; color:var(--muted); cursor:pointer; }
.u-sim li b { color:var(--soft); font-weight:600; } .u-sim li.on { color:var(--soft); } .u-sim li.on b { color:#ffb347; }
.u-sim li code { font-size:11.5px; } .u-sim .guess { margin:8px 0 0; padding-top:8px; border-top:1px solid var(--line); color:var(--muted); }
.u-sim .guess b { color:var(--soft); }
.u-stage { position:relative; height:min(78vh, 760px); border:1px solid var(--line); border-radius:12px; overflow:hidden;
  background:radial-gradient(circle at 50% 50%, #0d1520 0%, #05070a 70%); touch-action:none; }
.universe:fullscreen .u-stage { height:calc(100vh - 130px); }
.u-stage canvas { display:block; width:100%; height:100%; cursor:grab; }
.u-stage canvas.drag { cursor:grabbing; }
.u-tip { position:absolute; pointer-events:none; max-width:300px; background:rgba(20,27,36,.96); border:1px solid var(--line);
  border-radius:8px; padding:7px 10px; font-size:13px; color:var(--soft); }
.u-tip b { color:var(--ink); }
.u-info { position:absolute; top:10px; right:10px; width:min(320px, 70%); max-height:calc(100% - 20px); overflow:auto;
  background:rgba(20,27,36,.97); border:1px solid var(--line); border-radius:10px; padding:12px 14px; font-size:14px; }
.u-info h3 { margin:0 0 4px; font-size:17px; } .u-info h4 { margin:12px 0 4px; font-size:13px; color:var(--muted); font-weight:600; }
.u-info button.u-go { background:none; border:none; color:var(--accent); padding:0; font:inherit; cursor:pointer; text-align:left; }
.u-info .u-close { position:absolute; top:6px; right:8px; background:none; border:none; color:var(--muted); font-size:18px; cursor:pointer; }
.u-hint { position:absolute; left:10px; bottom:8px; font-size:12px; color:var(--muted); pointer-events:none; }
/* a link that picks some repos (#only=, #set=, #title=) – and with &bare=1 nothing but the map */
.u-set { display:flex; flex-wrap:wrap; gap:4px 12px; align-items:baseline; margin:0 0 10px; }
.u-set b { font-size:21px; color:var(--ink); } .u-set .meta a { white-space:nowrap; }
html.u-bare nav.toc, html.u-bare main > *:not(#universe), html.u-bare footer { display:none !important; }
html.u-bare .wrap { display:block; max-width:none; margin:0; padding:0; }
html.u-bare main { max-width:none; margin:0; padding:10px 14px 0; }
html.u-bare .universe { margin:0; } html.u-bare .u-stage { height:calc(100vh - 175px); min-height:320px; }
html.u-bare .universe > p.meta { display:none; }
"""

JS = r"""<script>
(function () {
  var sec = document.getElementById("universe");
  if (!sec) return;
  var stage = sec.querySelector(".u-stage"), cv = stage.querySelector("canvas"), ctx = cv.getContext("2d");
  var tip = stage.querySelector(".u-tip"), info = stage.querySelector(".u-info"), hint = stage.querySelector(".u-hint");
  var D, N, E, adj = [], fams, W = 0, H = 0, dpr = 1;
  var view = {s: 1, x: 0, y: 0}, off = {}, owner = "", chan = "", types = {b: true, r: true, u: false}, mode = "bus";
  var hover = -1, sel = -1, active = false;
  var S = null, simData = null;     // the sentence being followed, and sim.json
  // a link may pick some repos: #only=a,b,c or #set=<a JSON file {title, only}>, a #title= for them, and
  // &bare=1 for the map alone. Those stay in the address while the map is used (KEEP).
  var Q = new URLSearchParams(location.hash.slice(1)), PICK = null, PICKN = 0, BARE = Q.get("bare") === "1", KEEP = "";
  ["only", "set", "title", "bare", "turn"].forEach(function (k) { if (Q.get(k)) KEEP += k + "=" + encodeURIComponent(Q.get(k)) + "&"; });
  if (BARE) document.documentElement.classList.add("u-bare");
  function here(rest) {
    var h = (KEEP + (rest || "")).replace(/&$/, "");
    return location.pathname + location.search + (h ? "#" + h : "");
  }

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
    return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  function shown(i) { var n = N[i]; return (!PICK || !!PICK[i]) && !off[n.f] && (owner === "" || String(n.o) === owner) && (chan === "" || !!(n.c && n.c[chan])); }
  // two views: who talks to whom over the bus, and what is built on what
  function X(n) { return mode === "deps" ? n.x2 : n.x; }
  function Y(n) { return mode === "deps" ? n.y2 : n.y; }
  function hub(n) { return mode === "deps" ? !!n.hd : !!n.h; }
  function edgeOn(e) { return (mode === "deps" ? e[2] === "u" : types[e[2]]) && shown(e[0]) && shown(e[1]); }
  function rad(n) {
    var k = mode === "deps" ? (n.u || 0) * 2 : n.b;
    return (hub(n) ? 7 : 3.4) + Math.min(9, Math.sqrt(k) * (hub(n) ? 0.8 : 0.6));
  }
  function sx(n) { return X(n) * view.s + view.x; }
  function sy(n) { return Y(n) * view.s + view.y; }
  function r(n) { return Math.max(2.6, rad(n) * Math.pow(view.s, 0.45)); }

  function size() {
    dpr = window.devicePixelRatio || 1;
    W = stage.clientWidth; H = stage.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr;
  }
  function fit() {
    var x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    N.forEach(function (n, i) { if (!shown(i)) return;
      x0 = Math.min(x0, X(n)); y0 = Math.min(y0, Y(n)); x1 = Math.max(x1, X(n)); y1 = Math.max(y1, Y(n)); });
    if (x0 > x1) { x0 = y0 = 0; x1 = y1 = 1000; }
    var pad = 40;
    view.s = Math.min((W - 2 * pad) / Math.max(1, x1 - x0), (H - 2 * pad) / Math.max(1, y1 - y0));
    view.x = (W - (x1 - x0) * view.s) / 2 - x0 * view.s;
    view.y = (H - (y1 - y0) * view.s) / 2 - y0 * view.s;
  }
  function neighbours(i) {
    var s = {}; s[i] = 1;
    (adj[i] || []).forEach(function (k) { var e = E[k]; if (edgeOn(e)) { s[e[0]] = 1; s[e[1]] = 1; } });
    return s;
  }

  function draw() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    var focus = sel >= 0 ? sel : hover, near = focus >= 0 ? neighbours(focus) : null;
    if (S) { focus = -1; near = S.seen; }     // following a sentence: everything else steps back
    var style = {b: "rgba(34,167,240,", r: null, u: mode === "deps" ? "rgba(255,179,71," : "rgba(160,172,190,"};
    // the edges, faint, then the focused repo's on top
    (mode === "deps" ? ["u"] : ["u", "b", "r"]).forEach(function (t) {
      if (mode !== "deps" && !types[t]) return;
      E.forEach(function (e) {
        if (e[2] !== t || !edgeOn(e)) return;
        var a = N[e[0]], b = N[e[1]], lit = near && (e[0] === focus || e[1] === focus);
        if (near && !lit) { ctx.globalAlpha = 0.025; } else { ctx.globalAlpha = lit ? 0.85 : (t === "b" ? Math.min(0.35, 0.07 + e[3] * 0.01) : t === "r" ? 0.16 : mode === "deps" ? 0.13 : 0.08); }
        ctx.strokeStyle = t === "r" ? fams[a.f].color : style[t] + "1)";
        ctx.lineWidth = lit ? 1.6 : (t === "b" ? Math.min(2.5, 0.5 + Math.log(1 + e[3]) * 0.35) : mode === "deps" ? 0.8 : 0.6);
        ctx.beginPath(); ctx.moveTo(sx(a), sy(a)); ctx.lineTo(sx(b), sy(b)); ctx.stroke();
      });
    });
    ctx.globalAlpha = 1;
    var labels = [];
    var way = S ? S.seen : null;
    if (way) near = way;
    N.forEach(function (n, i) {
      if (!shown(i) && !(way && way[i])) return;
      var x = sx(n), y = sy(n), rr = r(n);
      if (x < -20 || y < -20 || x > W + 20 || y > H + 20) return;
      ctx.globalAlpha = near && !near[i] ? 0.18 : 1;
      ctx.fillStyle = hub(n) ? "#0b1119" : fams[n.f].color;
      ctx.beginPath(); ctx.arc(x, y, rr, 0, 6.2832); ctx.fill();
      if (hub(n)) { ctx.lineWidth = 2.2; ctx.strokeStyle = mode === "deps" ? "#ffb347" : fams[0].color; ctx.stroke(); }
      if (i === focus) { ctx.lineWidth = 2; ctx.strokeStyle = "#fff"; ctx.beginPath(); ctx.arc(x, y, rr + 3, 0, 6.2832); ctx.stroke(); }
      if (hub(n) || (near && near[i]) || rr > 7.5 || (PICK && PICKN <= 60)) labels.push([n, x, y, rr, near && !near[i]]);
    });
    ctx.font = "12px system-ui, sans-serif"; ctx.textBaseline = "middle"; ctx.lineJoin = "round";
    labels.forEach(function (l) {
      var n = l[0], name = n.n.replace(/^ovos-/, "");
      ctx.globalAlpha = l[4] ? 0.3 : 1;
      ctx.font = (hub(n) ? "600 13px" : "12px") + " system-ui, sans-serif";
      ctx.lineWidth = 3.5; ctx.strokeStyle = "rgba(5,7,10,.9)"; ctx.strokeText(name, l[1] + l[3] + 4, l[2]);
      ctx.fillStyle = hub(n) ? "#fff" : "#c7d0dc"; ctx.fillText(name, l[1] + l[3] + 4, l[2]);
    });
    ctx.globalAlpha = 1;
    if (S) drawSim();
  }
  var queued = false;
  function redraw() { if (!queued) { queued = true; requestAnimationFrame(function () { queued = false; draw(); }); } }

  function hit(px, py) {
    var best = -1, bd = 1e9;
    N.forEach(function (n, i) {
      if (!shown(i)) return;
      var dx = sx(n) - px, dy = sy(n) - py, d = dx * dx + dy * dy, rr = r(n) + 5;
      if (d < rr * rr && d < bd) { bd = d; best = i; }
    });
    return best;
  }
  function partners(i) {
    var out = {b: [], r: [], u: [], on: [], by: [], hosted: []};
    (adj[i] || []).forEach(function (k) {
      var e = E[k], j = e[0] === i ? e[1] : e[0];
      if (!shown(j)) return;
      if (e[2] === "r") (e[0] === i ? out.r : out.hosted).push([j, 1]);
      else if (e[2] === "u") (e[0] === i ? out.on : out.by).push([j, 1]);
      else out[e[2]].push([j, e[3]]);
    });
    out.b.sort(function (a, b) { return b[1] - a[1]; });
    return out;
  }
  function list(items, more) {
    var shown = items.slice(0, more || 14).map(function (x) {
      return '<button class="u-go" data-i="' + x[0] + '">' + esc(N[x[0]].n) + "</button>" + (x[1] > 1 ? ' <span class="meta">' + x[1] + "</span>" : "");
    }).join(", ");
    return shown + (items.length > (more || 14) ? ' <span class="meta">+' + (items.length - (more || 14)) + "</span>" : "");
  }
  function show(i) {
    sel = i;
    if (i < 0) { info.hidden = true; history.replaceState(null, "", here()); redraw(); return; }
    var n = N[i], p = partners(i), h = [];
    h.push('<button class="u-close" aria-label="Close">×</button><h3><a data-p="' + esc(n.n) + '">' + esc(n.n) + "</a></h3>");
    h.push('<div class="meta">' + esc(n.k) + " · " + esc(D.owners[n.o]) + (n.v ? " · " + esc(n.v) : "") + "</div>");
    if (n.d) h.push("<p>" + esc(n.d) + "</p>");
    if (D.channels.length) h.push("<h4>OVOS channels</h4>" + D.channels.map(function (c) {
      return n.c && n.c[c] ? esc(c) + " <code>" + esc(n.c[c]) + "</code>" : '<span class="meta">not in ' + esc(c) + "</span>"; }).join("<br>"));
    if (p.r.length) h.push("<h4>Runs in</h4>" + list(p.r));
    if (p.b.length) h.push("<h4>Talks over the bus with " + p.b.length + "</h4>" + list(p.b));
    if (p.hosted.length) h.push("<h4>Runs " + p.hosted.length + " plugins and skills</h4>" + list(p.hosted, 24));
    if (p.on.length) h.push("<h4>Built on " + p.on.length + "</h4>" + list(p.on));
    if (p.by.length) h.push("<h4>Used by " + p.by.length + "</h4>" + list(p.by, 24));
    h.push('<p><a data-p="' + esc(n.n) + '">Its page: messages, settings, code →</a></p>');
    info.innerHTML = h.join("");
    info.querySelectorAll("a[data-p]").forEach(function (a) {
      a.href = "c-" + encodeURIComponent(a.dataset.p) + ".html";
      if (BARE) { a.target = "_blank"; a.rel = "noopener"; }
    });
    info.hidden = false;
    history.replaceState(null, "", here("map=" + encodeURIComponent(n.n)));
    redraw();
  }
  function centre(i) {
    var n = N[i];
    view.s = Math.max(view.s, 1.6);
    view.x = W / 2 - X(n) * view.s; view.y = H / 2 - Y(n) * view.s;
  }

  // moving, zooming, pointing
  var pointers = {}, start = null, pinch = null;
  function zoom(f, px, py) {
    var s = Math.max(0.2, Math.min(25, view.s * f));
    f = s / view.s;
    view.x = px - (px - view.x) * f; view.y = py - (py - view.y) * f; view.s = s;
    redraw();
  }
  function local(ev) { var b = cv.getBoundingClientRect(); return [ev.clientX - b.left, ev.clientY - b.top]; }
  cv.addEventListener("pointerdown", function (ev) {
    cv.setPointerCapture(ev.pointerId);
    pointers[ev.pointerId] = local(ev);
    var ids = Object.keys(pointers);
    if (ids.length === 2) {
      var a = pointers[ids[0]], b = pointers[ids[1]];
      pinch = {d: Math.hypot(a[0] - b[0], a[1] - b[1]), s: view.s};
      start = null;
    } else {
      start = {p: local(ev), x: view.x, y: view.y, moved: false};
    }
  });
  cv.addEventListener("pointermove", function (ev) {
    var p = local(ev);
    if (pointers[ev.pointerId]) pointers[ev.pointerId] = p;
    var ids = Object.keys(pointers);
    if (pinch && ids.length === 2) {
      var a = pointers[ids[0]], b = pointers[ids[1]], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      zoom(pinch.s * d / pinch.d / view.s, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
      return;
    }
    if (start) {
      var dx = p[0] - start.p[0], dy = p[1] - start.p[1];
      if (Math.abs(dx) + Math.abs(dy) > 4) { start.moved = true; cv.classList.add("drag"); }
      if (start.moved) { view.x = start.x + dx; view.y = start.y + dy; tip.hidden = true; redraw(); return; }
    }
    var i = hit(p[0], p[1]);
    if (i !== hover) { hover = i; redraw(); }
    if (i >= 0) {
      var n = N[i];
      tip.innerHTML = "<b>" + esc(n.n) + "</b><br>" + esc(n.k) + " · " + esc(D.owners[n.o]) +
        (n.d ? "<br>" + esc(n.d) : "") + (mode === "deps" && n.u ? "<br><span class=\"meta\">" + n.u + " repos here are built on it</span>" : "") + (chan && n.c && n.c[chan] ? "<br>" + esc(chan) + ": <code>" + esc(n.c[chan]) + "</code>" : "") + (n.b ? "<br><span class=\"meta\">talks over the bus with " + n.b + "</span>" : "");
      tip.hidden = false;
      tip.style.left = Math.min(p[0] + 14, W - 310) + "px"; tip.style.top = Math.min(p[1] + 14, H - 90) + "px";
    } else tip.hidden = true;
  });
  function up(ev) {
    var was = start;
    delete pointers[ev.pointerId];
    if (Object.keys(pointers).length < 2) pinch = null;
    cv.classList.remove("drag");
    if (was && !was.moved && ev.type === "pointerup") { active = true; hint.hidden = true; var p = local(ev); show(hit(p[0], p[1])); }
    start = null;
  }
  cv.addEventListener("pointerup", up);
  cv.addEventListener("pointercancel", up);
  cv.addEventListener("pointerleave", function () { if (hover >= 0) { hover = -1; redraw(); } tip.hidden = true; });
  cv.addEventListener("wheel", function (ev) {
    // the page scrolls past the map until the map is clicked (or is full screen), then the wheel zooms
    if (!active && !document.fullscreenElement && !ev.ctrlKey && !ev.metaKey) { hint.hidden = false; return; }
    ev.preventDefault();
    var p = local(ev);
    zoom(Math.exp(-ev.deltaY * 0.0015), p[0], p[1]);
  }, {passive: false});
  info.addEventListener("click", function (ev) {
    var b = ev.target.closest("button");
    if (!b) return;
    if (b.classList.contains("u-close")) show(-1);
    else if (b.dataset.i) { var i = +b.dataset.i; centre(i); show(i); }
  });

  // the controls
  sec.querySelectorAll(".u-fam[data-f]").forEach(function (b) {
    b.addEventListener("click", function () {
      var f = b.dataset.f;
      off[f] = !off[f];
      b.setAttribute("aria-pressed", off[f] ? "false" : "true");
      if (sel >= 0 && !shown(sel)) show(-1);
      redraw();
    });
    b.addEventListener("dblclick", function () {      // only this family
      sec.querySelectorAll(".u-fam[data-f]").forEach(function (o) { off[o.dataset.f] = o !== b; o.setAttribute("aria-pressed", o === b ? "true" : "false"); });
      fit(); redraw();
    });
  });
  sec.querySelector("#u-all").addEventListener("click", function () {
    off = {}; sec.querySelectorAll(".u-fam[data-f]").forEach(function (o) { o.setAttribute("aria-pressed", "true"); }); fit(); redraw();
  });
  sec.querySelector("#u-owner").addEventListener("change", function (ev) { owner = ev.target.value; fit(); redraw(); });
  sec.querySelector("#u-chan").addEventListener("change", function (ev) {
    chan = ev.target.value; if (sel >= 0 && !shown(sel)) show(-1); fit(); redraw(); });
  sec.querySelectorAll("[data-e]").forEach(function (c) {
    c.addEventListener("change", function () { types[c.dataset.e] = c.checked; redraw(); });
  });
  sec.querySelector("#u-fit").addEventListener("click", function () { fit(); redraw(); });
  sec.querySelectorAll("[data-mode]").forEach(function (b) {
    b.addEventListener("click", function () {
      mode = b.dataset.mode;
      sec.querySelectorAll("[data-mode]").forEach(function (o) { o.setAttribute("aria-pressed", o === b ? "true" : "false"); });
      sec.querySelectorAll(".u-lines").forEach(function (l) { l.hidden = mode === "deps"; });
      sec.querySelector(".u-says").textContent = mode === "deps" ?
        "What is built on what (pyproject.toml): the ringed points are what most repos here depend on." :
        "Who talks to whom over the bus; the ringed points are the services, each plugin by the one it runs in.";
      if (sel >= 0) { centre(sel); show(sel); } else fit();
      redraw();
    });
  });
  sec.querySelector("#u-in").addEventListener("click", function () { zoom(1.4, W / 2, H / 2); });
  sec.querySelector("#u-out").addEventListener("click", function () { zoom(1 / 1.4, W / 2, H / 2); });
  sec.querySelector("#u-full").addEventListener("click", function () {
    if (document.fullscreenElement) document.exitFullscreen(); else if (sec.requestFullscreen) sec.requestFullscreen();
  });
  document.addEventListener("fullscreenchange", function () { setTimeout(function () { size(); fit(); redraw(); }, 50); });
  sec.querySelector("#u-find").addEventListener("change", function (ev) {
    var q = ev.target.value.trim().toLowerCase(), i = -1;
    N.forEach(function (n, k) { if (i < 0 && n.n.toLowerCase() === q) i = k; });
    if (i < 0) N.forEach(function (n, k) { if (i < 0 && n.n.toLowerCase().indexOf(q) >= 0) i = k; });
    if (i >= 0) { off[N[i].f] = false; owner = ""; chan = ""; sec.querySelector("#u-owner").value = ""; sec.querySelector("#u-chan").value = ""; centre(i); show(i); }
  });

  // ---- follow a sentence: a simulation from the atlas' data (sim.json), not a running OVOS
  var EN_LIGHT = {the: 1, a: 1, an: 1, is: 1, it: 1, to: 1, of: 1, me: 1, my: 1, please: 1, "for": 1, "in": 1, on: 1,
               "do": 1, you: 1, i: 1, can: 1, could: 1, would: 1, will: 1, hey: 1, mycroft: 1, tell: 1, now: 1};
  var LIGHT = EN_LIGHT, LANG = "en-US", L = null, LANGS = {};   // the language picked, and its data (skills, light …)
  function setLight(list) { LIGHT = {}; if (LANG === "en-US") Object.keys(EN_LIGHT).forEach(function (w) { LIGHT[w] = 1; });
    (list || []).forEach(function (w) { LIGHT[w] = 1; }); }
  function words(s) { return String(s).toLowerCase().replace(/[^\p{L}\p{N}{}' ]+/gu, " ").split(/\s+/).filter(Boolean); }
  function weight(t) { return LIGHT[t] ? 0.15 : 1; }
  function likeness(u, sample) {
    var set = {}, said = {}, slots = 0, common = 0, onlyS = 0, onlyU = 0, heavy = 0;
    words(sample).forEach(function (t) { if (t.charAt(0) === "{") slots++; else set[t] = 1; });
    u.forEach(function (t) { said[t] = 1; });
    var shared = 0;
    Object.keys(set).forEach(function (t) { if (said[t]) { common += weight(t); if (!LIGHT[t]) shared++; } else onlyS += weight(t); });
    Object.keys(said).forEach(function (t) { if (!set[t]) { onlyU += weight(t); if (!LIGHT[t]) heavy++; } });
    // a {slot} takes the real words it is filled with (not "it" or "me"), and a sentence with slots is a little less
    // sure than one said word for word
    onlyU = Math.max(0, onlyU - Math.min(heavy, slots));
    // a template with slots that shares less than two real words with the sentence ("make {x} {y}" and "make me a
    // sandwich") is mostly slots: it counts half
    return common ? common / (common + onlyS + onlyU) * Math.pow(0.92, slots) * (slots && shared < 2 ? 0.5 : 1) : 0;
  }
  // a skill's .intent templates – (a|b), [maybe], {slot} – unfolded into its sentences, as ovos-spec-tools'
  // expand does (at most 400 a template, 1500 an intent), once for each intent
  function unfold(tpl) {
    tpl = tpl.replace(/<[^>]*>/g, "{x}").replace(/\{[^}]*\}/g, "{x}");
    var i = 0;
    function seq() {
      var outs = [""];
      while (i < tpl.length) {
        var c = tpl.charAt(i), part;
        if (c === "|" || c === ")" || c === "]") break;
        if (c === "(" || c === "[") { i++; part = alts(); i++; if (c === "[") part = part.concat([""]); }
        else { var j = i; while (j < tpl.length && "()[]|".indexOf(tpl.charAt(j)) < 0) j++; part = [tpl.slice(i, j)]; i = j; }
        var next = [];
        outs.forEach(function (o) { part.forEach(function (q) { if (next.length < 400) next.push(o + q); }); });
        outs = next;
      }
      return outs;
    }
    function alts() { var all = seq(); while (tpl.charAt(i) === "|") { i++; all = all.concat(seq()); } return all.slice(0, 400); }
    return alts().map(function (s) { return s.replace(/\s+/g, " ").trim(); }).filter(Boolean);
  }
  var UNFOLDED = {};
  function sentencesOf(s, intent) {
    var key = LANG + ":" + s[1] + ":" + intent;
    if (!UNFOLDED[key]) {
      var out = [];
      s[2][intent].forEach(function (tpl) { if (out.length < 1500) out = out.concat(unfold(tpl)); });
      UNFOLDED[key] = out.slice(0, 1500);
    }
    return UNFOLDED[key];
  }
  function guesses(text) {
    var u = words(text), all = [];
    L.skills.forEach(function (s) {
      if (PICK && PICK[s[0]] !== 1) return;     // only the skills the link picked
      Object.keys(s[2]).forEach(function (intent) {
        var best = 0, like = "";
        sentencesOf(s, intent).forEach(function (x) { var v = likeness(u, x); if (v > best) { best = v; like = x; } });
        if (best > 0) all.push({i: s[0], id: s[1], intent: intent, score: best, like: like});
      });
    });
    all.sort(function (a, b) { return b.score - a.score; });
    return all.slice(0, 5);
  }
  function short(s) { return String(s).replace(/^ovos-/, "").replace(/-pipeline(-plugin)?/, ""); }
  // like one of the stop pipeline's own sentences (ovos-core's stop intents), or begun the way the OCP plugin's
  // play sentences begin ("play …", "spil …"): in the language picked
  var SPECIALS = {};
  function special(kind) {
    var key = LANG + ":" + kind;
    if (!SPECIALS[key]) {
      var all = [];
      (L[kind] || []).forEach(function (tpl) { if (all.length < 1500) all = all.concat(unfold(tpl)); });
      SPECIALS[key] = all;
    }
    return SPECIALS[key];
  }
  function isStop(text) {
    var u = words(text);
    if (u.length > 5) return false;
    return special("stop").some(function (x) { return likeness(u, x) >= 0.75; });
  }
  function isPlay(text) {
    var first = words(text)[0];
    return !!first && special("ocp").some(function (x) { var w = words(x); return w.length > 1 && w[0] === first && w[w.length - 1].charAt(0) === "{"; });
  }
  function isQuestion(text) {
    if (/\?\s*$/.test(text)) return true;
    var first = words(text)[0];
    return !!first && (L.q || []).indexOf(first) >= 0;
  }
  // a real sentence from an OpenVoiceOS with ovos-xray (its ovos.xray.turn, in the link's #turn=): its pipeline,
  // which stage took it and how sure it was, who answered and what was said – drawn on the map instead of guessed
  var REAL = null;
  function readTurn(raw) {
    try {
      var b = raw.replace(/-/g, "+").replace(/_/g, "/"), j = JSON.parse(decodeURIComponent(escape(atob(b + "===".slice((b.length + 3) % 4)))));
      return j && j.heard && Array.isArray(j.stages) ? j : null;
    } catch (e) { return null; }
  }
  function realTop(t) {
    var w = t.winner || {}, st = (t.stages || []).filter(function (x) { return x.result === "match"; })[0] || {}, m = st.match || {};
    var sid = String(w.skill_id || m.skill_id || t.speaker || ""), base = pkg(sid.split(".")[0]), i = -1;
    N.forEach(function (n, k) { if (i < 0 && (pkg(n.n) === base || (n.p && pkg(n.p) === base))) i = k; });
    var intent = String(m.intent || "").split(":").pop().replace(/\.intent$/, "");
    return {i: i >= 0 ? i : null, id: sid.split(".")[0] || "a skill", intent: intent || "?", score: +(w.conf || m.conf || 0), like: null};
  }
  function plan(text, ch, real) {
    var d = simData, M = d.msgs, out = [], best = real ? [] : guesses(text), top = best[0];
    var pipe = real ? (real.pipeline || []) : (d.pipelines[ch] || d.pipelines[""] || []);
    function step(o) {
      o.nodes = (o.nodes || []).filter(function (x) { return x !== null && x !== undefined; });
      o.hops = (o.hops || []).filter(function (h) { return h[0] !== null && h[0] !== undefined && h[1] !== null && h[1] !== undefined; });
      o.msgs = (o.msgs || []).filter(Boolean);
      out.push(o);
    }
    var name = function (i) { return i !== null && i !== undefined && N[i] ? N[i].n : null; };
    step({title: "You speak", text: "You say “" + text + "”. " + (name(d.listener) || "The listener") + " hears the wake word" +
      (d.ww[0] ? " (" + d.ww[0].replace(/_/g, " ") + (d.ww[2] ? ", " + d.ww[2] : "") + ")" : "") +
      " and records" + (d.vad[1] ? " until " + d.vad[1] + " hears you stop" : "") + ".",
      nodes: [d.listener, d.ww[1], d.vad[0]], hops: [[d.listener, d.ww[1], "in"], [d.listener, d.vad[0], "in"]],
      msgs: [M.wake, M.record]});
    step({title: "Speech becomes text", text: (d.stt[1] || "The STT plugin") + ", inside the listener, turns the recording into text.",
      nodes: [d.listener, d.stt[0]], hops: [[d.listener, d.stt[0], "in"]]});
    var both = !!(d.bridged || {})[ch];
    step({title: "Over the bus to ovos-core", text: "The text goes out on the bus – ovos-messagebus carries every message. " +
      (real ? "" : both ? "ovos-bus-client sends it under its old name too, for those that still listen for that." :
       "Here it goes under its old name, which ovos-core listens for; the ovos.* name comes with the bridge in ovos-bus-client 2.x" +
       (Object.keys(d.bridged || {}).filter(function (c) { return d.bridged[c]; }).length ? " (on OVOS " +
        Object.keys(d.bridged).filter(function (c) { return d.bridged[c]; }).join(", ") + ")" : "") + "."),
      nodes: [d.listener, d.bus, d.core], hops: [[d.listener, d.bus, "bus"], [d.bus, d.core, "bus"]], msgs: [M.utterance, M.legacy_utt]});
    if (d.utt.length) step({title: "Tidied up", text: "Utterance transformers in ovos-core: " + d.utt.map(function (x) { return x[0]; }).join(", ") + ".",
      nodes: [d.core].concat(d.utt.map(function (x) { return x[1]; })), hops: d.utt.map(function (x) { return [d.core, x[1], "in"]; })});
    // each pipeline plugin in turn, with its own bar – this simulation's word match, not padatious' own
    // confidence (0.95 / 0.8 / 0.5): padatious-high takes a sentence that is very like one of a skill's, -medium
    // a fairly like one, -low a bit like one; common query takes questions; fallback-low takes the rest
    var bar = {high: 0.85, medium: 0.55, low: 0.4};   // lower than padatious: a skill's adapt keywords aren't compared here
    var question = isQuestion(text);
    var tried = [], hit = null, kind = null;
    if (real) {
      (real.stages || []).forEach(function (st) { if (hit) return; if (st.result === "match") hit = st.id; else tried.push(st.id); });
      kind = !hit ? null : /stop/.test(hit) ? "stop" : /ocp/.test(hit) ? "ocp" : /common-query/.test(hit) ? "query" :
             /fallback/.test(hit) ? "fallback" : "intent";
      if (kind === "intent") top = realTop(real);
    }
    for (var k = 0; !real && k < pipe.length; k++) {
      var s = pipe[k], lv = /-(high|medium|low)$/.exec(s);
      if (/stop-pipeline-plugin-high$/.test(s) && isStop(text)) { hit = s; kind = "stop"; break; }
      if (/ocp-pipeline-plugin-high$/.test(s) && isPlay(text)) { hit = s; kind = "ocp"; break; }
      if (top && /padatious|adapt/.test(s) && lv && top.score >= bar[lv[1]]) { hit = s; kind = "intent"; break; }
      if (question && /common-query/.test(s)) { hit = s; kind = "query"; break; }
      if (/fallback-pipeline-plugin-low$/.test(s)) { hit = s; kind = "fallback"; break; }
      tried.push(s);
    }
    step({title: "The pipeline, in order", text: "ovos-core asks its pipeline plugins one by one" + (real ? " (as this OVOS has them)" : ch ? " (as OVOS " + ch + " sets them up)" : "") +
      ": " + tried.concat(hit ? [hit] : []).map(short).join(" → ") + (hit ? " ✓" : " – none takes it") + ".",
      nodes: [d.core].concat(tried.map(function (s) { return d.stages[s]; }), [d.stages[hit]]),
      hops: tried.concat(hit ? [hit] : []).map(function (s) { return [d.core, d.stages[s], "in"]; }), seq: true});
    var speaker = d.core, speaks = true;
    if (kind === "stop") {
      speaks = false;
      step({title: "Stop", text: short(hit) + " takes it: ovos-core tells everything to stop – the skill that is talking, the music, a timer's sound.",
        nodes: [d.core, d.stages[hit], d.bus, d.audio], hops: [[d.core, d.bus, "bus"], [d.bus, d.audio, "bus"]], msgs: [M.stop, M.legacy_stop]});
    } else if (kind === "ocp") {
      speaks = false;
      step({title: "Something to play", text: short(hit) + " (OCP, the OVOS Common Play) takes play requests: it asks the media skills over the bus what they have for it and picks the best.",
        nodes: [d.core, d.stages[hit], d.bus], hops: [[d.core, d.bus, "bus"]], msgs: [M.ocp_query]});
      step({title: "It plays", text: "The chosen stream goes to the player in ovos-audio, and you hear the music – no speech needed.",
        nodes: [d.core, d.bus, d.audio], hops: [[d.core, d.bus, "bus"], [d.bus, d.audio, "bus"]], msgs: [M.ocp_play]});
    } else if (kind === "intent") {
      step({title: "A match", text: short(hit) + " matches " + top.id + " – its intent " + top.intent +
        (real ? " (" + Math.round(top.score * 100) + "% sure)" : " (most like “" + top.like + "”, " + Math.round(top.score * 100) + "%)") +
        (/adapt/.test(hit) ? " – adapt goes by a skill's keywords, padatious by its sentences" : "") +
        ". ovos-core tells everyone.",
        nodes: [d.core, d.stages[hit], d.bus], hops: [[d.core, d.bus, "bus"]], msgs: [M.matched]});
      var who = top.i !== null && N[top.i] ? N[top.i].n : top.id;
      step({title: "To the skill", text: "ovos-core sends the intent to " + who + " over the bus, by its own name.",
        nodes: [d.core, d.bus, top.i], hops: [[d.core, d.bus, "bus"], [d.bus, top.i, "bus"]],
        msgs: [[top.id + ":" + top.intent, null], M.start]});
      speaker = top.i;
      step({title: "The skill answers", text: who + " does what was asked and speaks its answer" +
        (real && real.said && real.said[0] ? ": “" + real.said[0] + "”" : "") + ".",
        nodes: [top.i, d.bus, d.audio], hops: [[top.i, d.bus, "bus"], [d.bus, d.audio, "bus"]], msgs: [M.speak, M.legacy_speak, M.complete]});
    } else if (kind === "query") {
      step({title: "A question for everyone", text: "No skill's sentences fit well enough, so " + short(hit) +
        " asks the question-answering skills over the bus and picks the best answer.",
        nodes: [d.core, d.stages[hit], d.bus], hops: [[d.core, d.bus, "bus"]], msgs: [M.query]});
      step({title: "The answer is spoken", text: "The best answer goes to ovos-audio.",
        nodes: [d.core, d.bus, d.audio], hops: [[d.core, d.bus, "bus"], [d.bus, d.audio, "bus"]], msgs: [M.speak]});
    } else {
      step({title: "Nothing fits", text: "No pipeline plugin takes it. The fallback skills are asked last" +
        (hit ? " (" + short(hit) + ")" : "") + "; when none answers, ovos-core says it didn't understand.",
        nodes: [d.core, d.stages[hit], d.bus], hops: [[d.core, d.bus, "bus"]], msgs: [M.unmatched, M.failure]});
      step({title: "The reply is spoken", text: "The “I don't understand” goes to ovos-audio.",
        nodes: [d.core, d.bus, d.audio], hops: [[d.core, d.bus, "bus"], [d.bus, d.audio, "bus"]], msgs: [M.speak]});
    }
    if (speaks) step({title: "Text becomes speech", text: "ovos-audio " + (d.dialog.length ? "runs the dialog transformers (" +
      d.dialog.map(function (x) { return x[0]; }).join(", ") + ") and " : "") + "gives the text to " + (d.tts[1] || "the TTS plugin") + ".",
      nodes: [d.audio, d.tts[0]].concat(d.dialog.map(function (x) { return x[1]; })),
      hops: [[d.audio, d.tts[0], "in"]].concat(d.dialog.map(function (x) { return [d.audio, x[1], "in"]; }))});
    if (speaks) step({title: "You hear it", text: "ovos-audio plays it and says on the bus when it starts and stops – the listener hears that and doesn't take its own voice for yours.",
      nodes: [d.audio, d.bus, d.listener], hops: [[d.audio, d.bus, "bus"], [d.bus, d.listener, "bus"]], msgs: [M.out_start, M.out_end]});
    step({title: "Handled", text: "ovos-core ends the sentence with the one end-marker every sentence gets.",
      nodes: [d.core, d.bus], hops: [[d.core, d.bus, "bus"]], msgs: [M.handled]});
    return {steps: out, best: best, speaker: speaker, order: tried.concat(hit ? [hit] : []), hit: hit, kind: kind,
            top: kind === "intent" ? top : null};
  }
  function simShow() {
    var box = stage.querySelector(".u-sim"), h = [];
    h.push('<button class="u-close" aria-label="Stop following">×</button><h3>Following “' + esc(S.text) + '”</h3>');
    var li = langInfo(LANG);
    if (S.real) h.push('<div class="meta">What this OpenVoiceOS did, from its x-ray (ovos-xray), drawn on the atlas’ map</div>');
    else h.push('<div class="meta">A simulation from the atlas’ data, ' + (S.ch ? "OVOS " + esc(S.ch) : "ovos-config’s defaults") +
           (LANG !== "en-US" ? ", in " + esc(li.name) : "") + "</div>");
    if (!S.real && li && li.cover < 0.6) h.push('<div class="meta warnish">' + esc(li.name) + " has " + Math.round(li.cover * 100) +
      "% as many intents as English, so more sentences end with common query or the fallback – that says how far its translation has come.</div>");
    h.push('<div class="ctl"><button data-s="prev" aria-label="Back">◀</button><button data-s="play">' + (S.playing ? "❚❚ Pause" : "▶ Play") +
           '</button><button data-s="next" aria-label="Next">▶|</button></div><ol>');
    S.plan.steps.forEach(function (st, k) {
      h.push('<li data-k="' + k + '"' + (k === S.k ? ' class="on"' : "") + "><b>" + esc(st.title) + "</b><br>" + esc(st.text) +
        (st.msgs.length ? "<br>" + st.msgs.map(function (m) {
          return m[1] ? '<a data-h="' + esc(m[1]) + '"><code>' + esc(m[0]) + "</code></a>" : "<code>" + esc(m[0]) + "</code>"; }).join(" ") : "") + "</li>");
    });
    h.push("</ol>");
    if (S.cmp) {
      var told = {stop: "stop", ocp: "OCP plays it", query: "common query asks around", fallback: "the fallback"};
      var said = function (p) { return p.kind === "intent" ? p.top.id + " · " + p.top.intent : (told[p.kind] || "nobody"); };
      var col = function (ch, p) {
        return '<div><b>' + esc(ch ? "OVOS " + ch : "defaults") + "</b><ol class=\"cmp\">" + p.order.map(function (s) {
          return "<li" + (s === p.hit ? ' class="hit"' : "") + ">" + esc(short(s)) + (s === p.hit ? " ✓" : "") + "</li>"; }).join("") +
          "</ol>→ " + esc(said(p)) + "</div>";
      };
      var same = said(S.plan) === said(S.cmp) && S.plan.order.join() === S.cmp.order.join();
      h.push('<div class="sidebyside"><div class="meta">Side by side – ' + (same ? "the same on both" :
        (said(S.plan) === said(S.cmp) ? "the same answer, a different way there" : "<b>a different answer</b>")) + "</div>" +
        col(S.ch, S.plan) + col(S.cmpCh, S.cmp) + "</div>");
    }
    if (S.plan.best.length) h.push('<div class="guess"><b>Which skill?</b> Its sentences most like yours: ' + S.plan.best.slice(0, 3).map(function (g) {
      return esc(N[g.i].n) + " · " + esc(g.intent) + " " + Math.round(g.score * 100) + "%"; }).join(", ") +
      ". OVOS' own matchers (padatious, adapt) decide differently in the details.</div>");
    box.innerHTML = h.join("");
    box.querySelectorAll("a[data-h]").forEach(function (a) { a.href = a.dataset.h; });
    box.hidden = false;
    var on = box.querySelector("li.on");
    if (on) on.scrollIntoView({block: "nearest"});
  }
  function simGo(k) {
    S.k = Math.max(0, Math.min(S.plan.steps.length - 1, k)); S.t = 0;
    S.seen = {};
    for (var j = 0; j <= S.k; j++) S.plan.steps[j].nodes.forEach(function (i) { S.seen[i] = 1; });
    simShow(); redraw();
  }
  function hopXY(h) { return [sx(N[h[0]]), sy(N[h[0]]), sx(N[h[1]]), sy(N[h[1]])]; }
  function drawSim() {
    // the way so far, faint; this step's hops bright, a dot travelling along them
    for (var j = 0; j < S.k; j++) S.plan.steps[j].hops.forEach(function (h) {
      var c = hopXY(h);
      ctx.globalAlpha = 0.45; ctx.lineWidth = 1.6; ctx.setLineDash(h[2] === "in" ? [4, 4] : []);
      ctx.strokeStyle = h[2] === "in" ? "#ffb347" : "#22a7f0";
      ctx.beginPath(); ctx.moveTo(c[0], c[1]); ctx.lineTo(c[2], c[3]); ctx.stroke();
    });
    var st = S.plan.steps[S.k], hops = st.hops;
    hops.forEach(function (h) {
      var c = hopXY(h);
      ctx.globalAlpha = 1; ctx.lineWidth = 3; ctx.setLineDash(h[2] === "in" ? [6, 5] : []);
      ctx.strokeStyle = h[2] === "in" ? "#ffb347" : "#22a7f0";
      ctx.beginPath(); ctx.moveTo(c[0], c[1]); ctx.lineTo(c[2], c[3]); ctx.stroke();
    });
    ctx.setLineDash([]);
    st.nodes.forEach(function (i) {
      var n = N[i], x = sx(n), y = sy(n), rr = r(n) + 6;
      ctx.globalAlpha = 0.9; ctx.lineWidth = 2.5; ctx.strokeStyle = "#ffb347";
      ctx.beginPath(); ctx.arc(x, y, rr, 0, 6.2832); ctx.stroke();
      ctx.globalAlpha = 1; ctx.font = "600 13px system-ui, sans-serif"; ctx.lineWidth = 3.5; ctx.strokeStyle = "rgba(5,7,10,.9)";
      ctx.strokeText(n.n.replace(/^ovos-/, ""), x + rr + 4, y); ctx.fillStyle = "#fff"; ctx.fillText(n.n.replace(/^ovos-/, ""), x + rr + 4, y);
    });
    if (hops.length) {
      var t = Math.min(0.999, S.t), along = st.seq ? hops.length * t : t, k = st.seq ? Math.floor(along) : 0, f = st.seq ? along - k : t;
      (st.seq ? [hops[k]] : hops.filter(function (h, q) { return q === Math.min(hops.length - 1, Math.floor(t * hops.length)); })).forEach(function (h) {
        var c = hopXY(h), ff = st.seq ? f : (t * hops.length) % 1;
        var x = c[0] + (c[2] - c[0]) * ff, y = c[1] + (c[3] - c[1]) * ff;
        ctx.globalAlpha = 1; ctx.fillStyle = h[2] === "in" ? "#ffb347" : "#ffffff";
        ctx.beginPath(); ctx.arc(x, y, 5.5, 0, 6.2832); ctx.fill();
      });
    }
    ctx.globalAlpha = 1;
  }
  var last = 0;
  function tick(now) {
    if (!S) return;
    var dt = last ? now - last : 16; last = now;
    if (S.playing) {
      S.t += dt / 1700;
      if (S.t > 1.35) {
        if (S.k < S.plan.steps.length - 1) simGo(S.k + 1);
        else { S.playing = false; S.t = 1; simShow(); }
      }
      draw();
    }
    requestAnimationFrame(tick);
  }
  function fitTo(list) {
    var x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    list.forEach(function (i) { var n = N[i]; x0 = Math.min(x0, X(n)); y0 = Math.min(y0, Y(n)); x1 = Math.max(x1, X(n)); y1 = Math.max(y1, Y(n)); });
    if (x0 > x1) return fit();
    var pad = 90, left = Math.min(380, W * 0.45);
    view.s = Math.min(4, (W - left - 2 * pad) / Math.max(60, x1 - x0), (H - 2 * pad) / Math.max(60, y1 - y0));
    view.x = left + (W - left - (x1 - x0) * view.s) / 2 - x0 * view.s;
    view.y = (H - (y1 - y0) * view.s) / 2 - y0 * view.s;
  }
  function langInfo(code) { return (simData && simData.langs || []).filter(function (l) { return l.code === code; })[0] || {name: code, cover: 1}; }
  function load() {
    return (simData ? Promise.resolve(simData) : fetch("sim.json").then(function (r) { return r.json(); })).then(function (d) {
      simData = d;
      if (LANG === "en-US") return d;
      if (LANGS[LANG]) return LANGS[LANG];
      return fetch("sim-" + LANG + ".json").then(function (r) { return r.json(); }).then(function (x) { LANGS[LANG] = x; return x; });
    }).then(function (x) { L = x; setLight(x.light); return simData; });
  }
  function follow(text) {
    text = String(text || "").trim();
    if (!text) return;
    if (mode !== "bus") sec.querySelector('[data-mode="bus"]').click();
    show(-1);
    load().then(function (d) {
      // the channel chosen above the map, or testing: what the installer installs, so what most run
      var ch = chan && d.pipelines[chan] ? chan : d.pipelines.testing ? "testing" : "";
      var cmpCh = sec.querySelector("#u-cmp").value;
      var real = REAL && REAL.heard && REAL.heard.text === text ? REAL : null;
      S = {text: text, ch: ch, plan: plan(text, ch, real), real: !!real, k: 0, t: 0, playing: true, seen: {},
           cmpCh: cmpCh && cmpCh !== ch && d.pipelines[cmpCh] ? cmpCh : null};
      S.cmp = S.cmpCh && !real ? plan(text, S.cmpCh) : null;
      var all = {};
      S.plan.steps.forEach(function (st) { st.nodes.forEach(function (i) { all[i] = 1; }); });
      fitTo(Object.keys(all).map(Number));
      history.replaceState(null, "", here("say=" + encodeURIComponent(text) + (LANG !== "en-US" ? "&lang=" + LANG : "")));
      simGo(0); last = 0; requestAnimationFrame(tick);
    }).catch(function () { stage.querySelector(".u-sim").hidden = false; stage.querySelector(".u-sim").textContent = "The simulation can't be loaded."; });
  }
  function stopSim() { S = null; stage.querySelector(".u-sim").hidden = true; history.replaceState(null, "", here()); fit(); redraw(); }
  stage.querySelector(".u-sim").addEventListener("click", function (ev) {
    var b = ev.target.closest("button"), li = ev.target.closest("li");
    if (ev.target.closest("a")) return;
    if (b && b.classList.contains("u-close")) return stopSim();
    if (b && b.dataset.s === "play") { S.playing = !S.playing; if (S.playing && S.k === S.plan.steps.length - 1 && S.t >= 1) simGo(0); simShow(); last = 0; requestAnimationFrame(tick); return; }
    if (b && b.dataset.s === "prev") { S.playing = false; simGo(S.k - 1); return; }
    if (b && b.dataset.s === "next") { S.playing = false; simGo(S.k + 1); S.t = 1; redraw(); return; }
    if (li) { S.playing = false; simGo(+li.dataset.k); S.t = 1; redraw(); }
  });
  var FILL = {location: "paris", city: "paris", place: "paris", name: "alice", person: "alice", number: "five",
              duration: "ten minutes", time: "seven", date: "friday", query: "the moon", artist: "miles davis",
              word: "hello", language: "danish", what: "the dentist", item: "milk", plan: "today", day: "friday",
              song: "yesterday", genre: "jazz", room: "the kitchen", device: "the lamp", color: "blue", colour: "blue"};
  function random() {
    var pool = L.skills.filter(function (x) { return !PICK || PICK[x[0]] === 1; });
    if (!pool.length) pool = L.skills;
    var s = pool[Math.floor(Math.random() * pool.length)], ks = Object.keys(s[2]),
        tpl = s[2][ks[Math.floor(Math.random() * ks.length)]], line = tpl[Math.floor(Math.random() * tpl.length)];
    // the slots' names kept, so the sentence can be filled before it is unfolded
    var named = line.replace(/\{([^}:]+)(:[^}]*)?\}/g, function (m, slot) {
      return (LANG === "en-US" && FILL[slot]) || (LANG === "en-US" ? slot.replace(/_/g, " ") : "…"); });
    var list = unfold(named.replace(/<[^>]*>/g, "it"));
    return list[Math.floor(Math.random() * list.length)] || named;
  }
  sec.querySelectorAll(".u-examples button").forEach(function (b) {
    b.addEventListener("click", function () {
      var say = sec.querySelector("#u-say");
      if (b.dataset.say !== "?") { say.value = b.dataset.say; follow(b.dataset.say); return; }
      load().then(function () { say.value = random(); follow(say.value); });
    });
  });
  // the language to follow a sentence in: the browser's own, when the atlas has it
  var lsel = sec.querySelector("#u-lang");
  function pickLang(code) {
    if (!lsel.querySelector('option[value="' + code + '"]')) return;
    LANG = code; lsel.value = code; L = null;
    sec.querySelectorAll(".u-examples button[data-say]").forEach(function (b) { b.hidden = LANG !== "en-US" && b.dataset.say !== "?"; });
    sec.querySelector("#u-say").placeholder = LANG === "en-US" ? "Follow a sentence: what time is it" : "Follow a sentence – or 🎲 for one of its skills' own";
  }
  lsel.addEventListener("change", function () { pickLang(lsel.value); if (S) follow(S.text); });
  sec.querySelector("#u-cmp").addEventListener("change", function () { if (S) follow(S.text); });
  (function () {
    var want = /lang=([^&]+)/.exec(location.hash);
    if (want) return pickLang(decodeURIComponent(want[1]));
    var codes = Array.prototype.map.call(lsel.options, function (o) { return o.value; });
    (navigator.languages || [navigator.language || ""]).some(function (b) {
      b = String(b).toLowerCase();
      var hit = codes.filter(function (c) { return c.toLowerCase() === b; })[0] ||
                codes.filter(function (c) { return c.split("-")[0].toLowerCase() === b.split("-")[0]; })[0];
      if (hit) { pickLang(hit); return true; }
      return false;
    });
  })();
  sec.querySelector("#u-go").addEventListener("click", function () { follow(sec.querySelector("#u-say").value || "what time is it"); });
  sec.querySelector("#u-say").addEventListener("keydown", function (ev) { if (ev.key === "Enter") follow(ev.target.value || "what time is it"); });

  // the repos a link picked, by repo or package name ("ovos-core[skills-essential]>=2" is ovos-core): those, the
  // services they run in and the ringed services they talk with. Its title is shown as text, never as markup.
  function pkg(s) { return String(s).toLowerCase().replace(/\[.*$/, "").replace(/[<>=!~;@ ].*$/, "").replace(/[-_.]+/g, "-").trim(); }
  function choose(names) {
    var want = {}, P = {}, n = 0;
    names.forEach(function (x) { if (pkg(x)) want[pkg(x)] = 1; });
    N.forEach(function (x, i) { if (want[pkg(x.n)] || (x.p && want[pkg(x.p)])) { P[i] = 1; n++; } });
    if (!n) return null;
    E.forEach(function (e) {
      var a = e[0], b = e[1];
      if (e[2] === "r" && P[a] === 1) P[b] = P[b] || 2;
      if (e[2] === "b") { if (P[a] === 1 && N[b].h) P[b] = P[b] || 2; if (P[b] === 1 && N[a].h) P[a] = P[a] || 2; }
    });
    PICKN = n;
    return P;
  }
  function banner(title, note) {
    var box = document.createElement("div");
    box.className = "u-set";
    var b = document.createElement("b");
    b.textContent = title;
    var m = document.createElement("span");
    m.className = "meta";
    m.textContent = note + " · ";
    var a = document.createElement("a");
    if (BARE) {
      a.href = here().replace(/(^|[#&])bare=1(&|$)/, "$1").replace(/[#&]$/, "");
      a.target = "_blank"; a.rel = "noopener"; a.textContent = "Open in OVOS Atlas ↗";
    } else { a.href = location.pathname + location.search; a.textContent = "Show the whole atlas"; }
    m.appendChild(a);
    if (title) box.appendChild(b);
    box.appendChild(m);
    sec.insertBefore(box, sec.firstChild);
  }
  function picked() {
    var only = Q.get("only"), set = Q.get("set"), title = (Q.get("title") || "").slice(0, 120);
    if (!only && !set) { if (title) banner(title, "OVOS Atlas"); return; }
    var got = only ? Promise.resolve({only: only.split(",")}) :
      (/^https:\/\//i.test(set) || !/^[a-z][a-z0-9+.-]*:/i.test(set) ? fetch(set).then(function (r) { return r.json(); }) : Promise.reject());
    return got.then(function (x) {
      var list = Array.isArray(x && x.only) ? x.only.map(String).slice(0, 2000) : [];
      title = title || String((x && x.title) || "").slice(0, 120);
      PICK = choose(list);
      var more = 0, count = {};
      if (PICK) Object.keys(PICK).forEach(function (k) { if (PICK[k] === 2) more++; count[N[k].f] = (count[N[k].f] || 0) + 1; });
      if (PICK) {     // the families' buttons count what the link picked; the owner menu has nothing to pick from
        sec.querySelectorAll(".u-fam[data-f]").forEach(function (b) {
          var c = count[b.dataset.f] || 0, s = b.querySelector("span");
          if (s) s.textContent = c;
          b.hidden = !c;
        });
        sec.querySelector("#u-owner").hidden = true;
      }
      banner(title, PICK ? PICKN + " repos picked by the link" + (more ? ", and " + more + " of OpenVoiceOS' services they use" : "") :
                           "none of the repos in the link is in the atlas – showing all of it");
    }).catch(function () { banner(title, "The list in the link can't be loaded – showing all of the atlas"); });
  }

  fetch("universe.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d; N = d.nodes; E = d.edges; fams = d.families;
    E.forEach(function (e, k) { (adj[e[0]] = adj[e[0]] || []).push(k); (adj[e[1]] = adj[e[1]] || []).push(k); });
    var dl = sec.querySelector("#u-names");
    dl.innerHTML = N.map(function (n) { return '<option value="' + esc(n.n) + '">'; }).join("");
    var os = sec.querySelector("#u-owner");
    d.owners.forEach(function (o, i) { var op = document.createElement("option"); op.value = i; op.textContent = o; os.appendChild(op); });
    var cmp = sec.querySelector("#u-cmp");
    if (!d.channels.length) cmp.hidden = true;
    d.channels.forEach(function (c) { var op = document.createElement("option"); op.value = c; op.textContent = "… and on OVOS " + c; cmp.appendChild(op); });
    var cs = sec.querySelector("#u-chan");
    if (!d.channels.length) cs.hidden = true;
    d.channels.forEach(function (c) { var op = document.createElement("option"); op.value = c;
      op.textContent = "As OVOS " + c + " installs it (" + N.filter(function (n) { return n.c && n.c[c]; }).length + ")"; cs.appendChild(op); });
    return picked();
  }).then(function () {
    size(); fit();
    if (/view=deps/.test(location.hash)) sec.querySelector('[data-mode="deps"]').click();
    var m = /map=([^&]+)/.exec(location.hash), want = m ? decodeURIComponent(m[1]) : null;
    if (want) N.forEach(function (n, i) { if (n.n === want) { centre(i); show(i); } });
    var say = /say=([^&]+)/.exec(location.hash);   // (#say=…&lang=… – the language was picked above)
    if (say) { sec.querySelector("#u-say").value = decodeURIComponent(say[1]); follow(decodeURIComponent(say[1])); }
    REAL = Q.get("turn") ? readTurn(Q.get("turn")) : null;
    if (REAL) {
      if (REAL.heard.lang) pickLang(REAL.heard.lang);
      sec.querySelector("#u-say").value = REAL.heard.text;
      follow(REAL.heard.text);
    }
    draw();
    if (window.ResizeObserver) new ResizeObserver(function () { size(); redraw(); }).observe(stage);
  }).catch(function () { stage.innerHTML = '<p style="padding:20px">The map can\'t be loaded – the <a href="components.html">list of components</a> has the same.</p>'; });
})();
</script>"""


def html(data, langs=None):
    """The map's markup, the families' buttons and its script, for the front page."""
    langs = langs or [{"code": "en-US", "name": "English", "cover": 1.0}]
    picker = ('<select id="u-lang" aria-label="The language to follow it in">' + "".join(
        f'<option value="{l["code"]}">{l["name"]}' + ("" if l["code"] == "en-US" else
        f' · {round(l["cover"] * 100)}% of the intents') + "</option>" for l in langs) + "</select>")
    n_bus = sum(1 for e in data["edges"] if e[2] == "b")
    return (f'<section class="universe" id="universe" aria-label="Map of the ecosystem"><style>{CSS}</style>'
            '<div class="u-bar">'
            '<input type="search" id="u-find" list="u-names" placeholder="Find a repo …" aria-label="Find a repo">'
            '<datalist id="u-names"></datalist>'
            '<select id="u-owner" aria-label="Owner"><option value="">Every owner</option></select>'
            '<select id="u-chan" aria-label="OVOS channel"><option value="">Every repo, any version</option></select>'
            '<span class="u-mode"><button type="button" data-mode="bus" aria-pressed="true">Bus</button>'
            '<button type="button" data-mode="deps" aria-pressed="false">Dependencies</button></span>'
            '<label class="u-lines"><input type="checkbox" data-e="b" checked> bus messages</label>'
            '<label class="u-lines"><input type="checkbox" data-e="r" checked> runs in</label>'
            '<label class="u-lines"><input type="checkbox" data-e="u"> built on</label>'
            '<button type="button" id="u-out" aria-label="Zoom out">−</button>'
            '<button type="button" id="u-in" aria-label="Zoom in">+</button>'
            '<button type="button" id="u-fit">Fit</button>'
            '<button type="button" id="u-full">⛶ Full screen</button></div>'
            f'<div class="u-fams">{chips(data)}<button type="button" class="u-fam" id="u-all">all</button></div>'
            '<div class="u-simbar"><input type="text" id="u-say" placeholder="Follow a sentence: what time is it" '
            'aria-label="A sentence to follow through OpenVoiceOS" maxlength="160">'
            + picker + '<button type="button" id="u-go">▶ Follow it</button>'
            '<select id="u-cmp" aria-label="Compare with another OVOS channel"><option value="">Compare with a channel …</option></select>'
            f'<span class="meta">A simulation from the atlas&#39; data – how it would roughly go, in {len(langs)} '
            f'language{"s" if len(langs) != 1 else ""}</span></div>'
            '<div class="u-examples">Try: ' + "".join(f'<button type="button" data-say="{s}">{s}</button>' for s in EXAMPLES)
            + '<button type="button" data-say="?" title="One of the skills&#39; own sentences, picked at random">'
            '🎲 a sentence from a skill</button></div>'
            '<div class="u-stage"><canvas role="img" aria-label="Every repo as a point, joined by the messages '
            'between them and the services they run in"></canvas><div class="u-tip" hidden></div>'
            '<aside class="u-info" hidden></aside><aside class="u-sim" hidden aria-live="polite"></aside>'
            '<div class="u-hint" hidden>Click the map, then scroll to zoom – or use + and −</div></div>'
            '<p class="u-says meta">Who talks to whom over the bus; the ringed points are the services, '
            'each plugin by the one it runs in.</p>'
            f'<p class="meta">{len(data["nodes"])} repos, {n_bus} pairs that talk over the bus. The services are the '
            'ringed points; each plugin sits by the one it runs in. Drag to move, scroll or pinch to zoom, click a repo '
            'to see who it talks to. Click a family to hide it, double-click to see only it. '
            'The ring outside: repos that neither talk over the bus nor run in a service. '
            'The same as a list: <a href="components.html">Components</a>.</p></section>' + JS)
