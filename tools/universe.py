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


def chips(data):
    """The family buttons above the map, with their counts."""
    count = defaultdict(int)
    for x in data["nodes"]:
        count[x["f"]] += 1
    return "".join(f'<button type="button" class="u-fam" data-f="{i}" aria-pressed="true">'
                   f'<i style="background:{f["color"]}"></i>{f["name"]} <span>{count[i]}</span></button>'
                   for i, f in enumerate(data["families"]) if count[i])


CSS = """
.universe { margin:18px 0 26px; }
.universe:fullscreen { background:var(--bg); padding:14px; overflow:auto; }
.u-bar { display:flex; flex-wrap:wrap; gap:8px 14px; align-items:center; margin:0 0 8px; font-size:14px; color:var(--soft); }
.u-bar input[type=search], .u-bar select { background:var(--card); color:var(--ink); border:1px solid var(--line);
  border-radius:8px; padding:5px 9px; font:inherit; }
.u-bar input[type=search] { min-width:220px; }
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

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
    return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  function shown(i) { var n = N[i]; return !off[n.f] && (owner === "" || String(n.o) === owner) && (chan === "" || !!(n.c && n.c[chan])); }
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
    N.forEach(function (n, i) {
      if (!shown(i)) return;
      var x = sx(n), y = sy(n), rr = r(n);
      if (x < -20 || y < -20 || x > W + 20 || y > H + 20) return;
      ctx.globalAlpha = near && !near[i] ? 0.18 : 1;
      ctx.fillStyle = hub(n) ? "#0b1119" : fams[n.f].color;
      ctx.beginPath(); ctx.arc(x, y, rr, 0, 6.2832); ctx.fill();
      if (hub(n)) { ctx.lineWidth = 2.2; ctx.strokeStyle = mode === "deps" ? "#ffb347" : fams[0].color; ctx.stroke(); }
      if (i === focus) { ctx.lineWidth = 2; ctx.strokeStyle = "#fff"; ctx.beginPath(); ctx.arc(x, y, rr + 3, 0, 6.2832); ctx.stroke(); }
      if (hub(n) || (near && near[i]) || rr > 7.5) labels.push([n, x, y, rr, near && !near[i]]);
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
    if (i < 0) { info.hidden = true; history.replaceState(null, "", location.pathname + location.search); redraw(); return; }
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
    info.querySelectorAll("a[data-p]").forEach(function (a) { a.href = "c-" + encodeURIComponent(a.dataset.p) + ".html"; });
    info.hidden = false;
    history.replaceState(null, "", "#map=" + encodeURIComponent(n.n));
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

  fetch("universe.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d; N = d.nodes; E = d.edges; fams = d.families;
    E.forEach(function (e, k) { (adj[e[0]] = adj[e[0]] || []).push(k); (adj[e[1]] = adj[e[1]] || []).push(k); });
    var dl = sec.querySelector("#u-names");
    dl.innerHTML = N.map(function (n) { return '<option value="' + esc(n.n) + '">'; }).join("");
    var os = sec.querySelector("#u-owner");
    d.owners.forEach(function (o, i) { var op = document.createElement("option"); op.value = i; op.textContent = o; os.appendChild(op); });
    var cs = sec.querySelector("#u-chan");
    if (!d.channels.length) cs.hidden = true;
    d.channels.forEach(function (c) { var op = document.createElement("option"); op.value = c;
      op.textContent = "As OVOS " + c + " installs it (" + N.filter(function (n) { return n.c && n.c[c]; }).length + ")"; cs.appendChild(op); });
    size(); fit();
    var m = /map=([^&]+)/.exec(location.hash), want = m ? decodeURIComponent(m[1]) : null;
    if (want) N.forEach(function (n, i) { if (n.n === want) { centre(i); show(i); } });
    draw();
    if (window.ResizeObserver) new ResizeObserver(function () { size(); redraw(); }).observe(stage);
  }).catch(function () { stage.innerHTML = '<p style="padding:20px">The map can\'t be loaded – the <a href="components.html">list of components</a> has the same.</p>'; });
})();
</script>"""


def html(data):
    """The map's markup, the families' buttons and its script, for the front page."""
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
            '<div class="u-stage"><canvas role="img" aria-label="Every repo as a point, joined by the messages '
            'between them and the services they run in"></canvas><div class="u-tip" hidden></div>'
            '<aside class="u-info" hidden></aside>'
            '<div class="u-hint" hidden>Click the map, then scroll to zoom – or use + and −</div></div>'
            '<p class="u-says meta">Who talks to whom over the bus; the ringed points are the services, '
            'each plugin by the one it runs in.</p>'
            f'<p class="meta">{len(data["nodes"])} repos, {n_bus} pairs that talk over the bus. The services are the '
            'ringed points; each plugin sits by the one it runs in. Drag to move, scroll or pinch to zoom, click a repo '
            'to see who it talks to. Click a family to hide it, double-click to see only it. '
            'The ring outside: repos that neither talk over the bus nor run in a service. '
            'The same as a list: <a href="components.html">Components</a>.</p></section>' + JS)
