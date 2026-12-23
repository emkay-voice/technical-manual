"""Build the technical manual's web version (emkay.ai/technical-manual/).

    python tools/scan.py      # reads the repos into data/catalog.json
    python tools/build.py     # then open site/index.html

Two kinds of pages, in the Emkay manual's look:

- written: README.md (the contents) and docs/NN-*.md, as in the manual
- made from data/catalog.json, so they follow the code:
    components.html        every repo, grouped by kind
    c-<repo>.html          one per repo: package, plugin type, settings, intents,
                           bus messages sent and heard, contracts, a diagram
    bus.html               every bus message by namespace
    bus-<namespace>.html   one namespace: who sends, who listens, the data, a diagram
    settings.html          every setting a user can change, and the mycroft.conf
                           Emkay and Emkay Home ship
    health.html            where docs/bus.yaml and the code don't agree

Nothing is loaded from elsewhere; icons are copied from the repos.
"""
import html
import json
import os
import posixpath
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

import markdown

try:
    import nh3   # cleans a repo's own markdown (SPEC.md, docs/…) before it is shown on the site
except ImportError:
    nh3 = None

#: the project: this repo (the Emkay technical manual), or another one's folder in MANUAL_ROOT – OVOS Atlas
#: keeps its README.md, docs/, images/, sources.yaml and site.yaml there and uses these tools
ROOT = Path(os.environ.get("MANUAL_ROOT") or Path(__file__).resolve().parent.parent)
SITE = ROOT / "site"
CATALOG = ROOT / "data" / "catalog.json"
OVOS_MANUAL = "https://openvoiceos.github.io/ovos-technical-manual/"
OVOS_MESSAGES = "https://openvoiceos.github.io/message_spec/"
GH = "https://github.com/"
LOCALIZE = "https://openvoiceos.github.io/ovos-localize/"


def localize_url(r):
    """The repo's page on OVOS Localize, where its texts are translated – None when it isn't there."""
    loc = r.get("localize")
    return f'{LOCALIZE}#/skill/{loc["id"]}' if loc else None
#: what is said of the project on its pages; site.yaml in the project changes any of it
S = {
    "title": "The Emkay technical manual",
    "brand": "TECHNICAL",
    "icon": "images/icons/emkay.png",
    "index": "The Emkay family, technically",
    "description": "The Emkay family's technical manual: every part, its settings and bus messages, "
                   "and how they fit together.",
    "url": "https://emkay.ai/technical-manual/",
    "repo": "emkay-voice/technical-manual",
    "made_by": "emkay-voice",
    "back": [["../manual/", "← the manual"], ["../atlas/", "→ OVOS Atlas"], ["../", "← emkay.ai"]],
    "family": "the family",              # "nobody in the family listens"
    "the_family": "the Emkay family",    # "every repo the Emkay family is made of"
    "doc": "docs/bus.yaml",              # where a repo's messages are described
    "outside": True,                     # OpenVoiceOS' messages shown apart from the family's own
    "group": "kind",                     # the components page: by kind, or by owner
    "owners": {},                        # owner -> how its group is headed
    "deeper": {},                        # owner -> a page that says more, {name} for the repo
    "health_intro": "",
    "no_code": "bus.yaml",               # "in the code" for a message only its description names
    "in": "family",                      # "Uses (family)"
    "bus_from": "each repo's <code>docs/bus.yaml</code>",
    "config_from": "Emkay and Emkay Home ship",
    "storage": "tm-wide",
    "universe": False,                   # the map of every repo on the front page (tools/universe.py)
    "history": True,
    "api": True,                         # api/: the atlas as JSON, and shields.io badges                     # night by night: what changed, feeds, ☆ watching (tools/history.py)
}
_conf = ROOT / "site.yaml"
if _conf.exists():
    import yaml
    S.update(yaml.safe_load(_conf.read_text(encoding="utf-8")) or {})

#: OpenVoiceOS' specifications (OVOS-PIPELINE-1, OVOS-AUDIO-1 …) and ovos-spec-tools, which names their topics
SPECS = "https://github.com/OpenVoiceOS/architecture"
SPEC_TOOLS = "https://github.com/OpenVoiceOS/ovos-spec-tools/blob/dev/docs/bus-namespaces.md"

#: the sender of a control-panel page's messages (ovos-control-panel, drawing the repo's controlpanel.json)
PANEL = "(control panel)"

#: messages that belong to OpenVoiceOS itself (described in its message spec), by prefix
OVOS_PREFIXES = ("mycroft.", "recognizer_loop:", "speak", "ovos.utterance.", "ovos.intent.", "intent.service.",
                 "ovos.common_play.", "ovos.common_query.", "question:", "ovos.skills.", "skillmanager.",
                 "gui.", "enclosure.", "ovos.session.", "ovos.persona.", "ovos.audio.", "ovos.phal.",
                 "ovos.notification.", "complete_intent_failure", "stop", "ovos.mic.", "ovos.stop",
                 "ovos.language.", "ovos.PHAL.", "ovos.shell.", "system.", "configuration.", "opm.",
                 "play:", "ovos.wallpaper.", "ovos.homescreen.", "ovos.alerts.",
                 "ovos.ocp.", "ovos.media.", "ovos.face.", "ovos.converse.", "ovos.fallback.", "padatious:",
                 "adapt:", "ovos.timer.", "ovos.volume.", "mycroft:", "hivemind.")
# The look of emkay.ai's own pages (kiosk/, capsule/), kept short.
CSS = """
:root { --bg:#05070a; --card:#141b24; --ink:#fff; --muted:#8a96a8; --line:#232c38;
        --accent:#22a7f0; --soft:#c7d0dc; --code:#0c1118; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
       font:17px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
a { color:var(--accent); }
.wrap { max-width:1180px; margin:0 auto; display:grid; grid-template-columns:250px 1fr; gap:40px; padding:0 22px; }
nav.toc { position:sticky; top:0; align-self:start; padding:26px 0; max-height:100vh; overflow:auto; font-size:15px; }
nav.toc .brand { display:flex; align-items:center; gap:10px; color:var(--ink); text-decoration:none;
                 letter-spacing:.25em; font-weight:300; font-size:19px; margin-bottom:18px; }
nav.toc .brand img { width:34px; height:34px; border-radius:8px; }
nav.toc ol { list-style:none; padding:0; margin:0; }
nav.toc li { margin:2px 0; }
nav.toc li a { display:block; padding:5px 10px; border-radius:8px; color:var(--soft); text-decoration:none; }
nav.toc li a:hover { background:var(--card); }
nav.toc li a.here { background:var(--card); color:var(--ink); border-left:3px solid var(--accent); }
nav.toc .back { display:block; margin-top:18px; color:var(--muted); text-decoration:none; font-size:14px; }
main { padding:26px 0 70px; min-width:0; }
h1 { font-weight:400; font-size:34px; margin:10px 0 18px; }
h2 { font-weight:500; font-size:24px; margin:42px 0 12px; padding-top:8px; border-top:1px solid var(--line); }
h3 { font-size:18px; margin:28px 0 8px; }
p, li { color:var(--soft); }
strong { color:var(--ink); }
img { max-width:100%; height:auto; border-radius:12px; vertical-align:middle; }
img[width="24"], img[width="40"], img[width="44"], img[width="48"] { border-radius:9px; }
img[align="right"] { float:right; margin:0 0 12px 18px; }
table { border-collapse:collapse; width:100%; margin:14px 0 20px; font-size:15px; display:block; overflow-x:auto; }
th, td { border-bottom:1px solid var(--line); padding:9px 10px; text-align:left; vertical-align:top; color:var(--soft); }
th { color:var(--ink); font-weight:600; }
td:first-child img { display:block; }
td img[width="40"], td img[width="44"] { width:44px; min-width:44px; height:44px; }
td:first-child:has(img) { width:64px; }
code { background:var(--code); border:1px solid var(--line); border-radius:6px; padding:1px 5px; font-size:.9em; color:#e6edf5; }
pre { background:var(--code); border:1px solid var(--line); border-radius:12px; padding:14px 16px; overflow-x:auto; line-height:1.45; }
pre code { background:none; border:0; padding:0; font-size:14px; }
blockquote { margin:18px 0; padding:12px 18px; background:#0c1a26; border-left:3px solid var(--accent); border-radius:0 12px 12px 0; }
blockquote p { margin:0; color:var(--ink); }
hr { border:0; border-top:1px solid var(--line); margin:30px 0; }
.pager { display:flex; justify-content:space-between; gap:14px; margin-top:50px; }
.pager a { flex:1; background:var(--card); border:1px solid var(--line); border-radius:14px; padding:12px 16px;
           text-decoration:none; color:var(--ink); }
.pager a small { display:block; color:var(--muted); }
.pager a.next { text-align:right; }
.langnote { background:#0c1a26; border:1px solid #1f3a52; border-radius:12px; padding:10px 14px; font-size:15px; margin:0 0 6px; }
footer { color:var(--muted); font-size:14px; margin-top:40px; }
.ask { margin-top:34px; padding:12px 14px; border:1px solid var(--line); border-radius:12px; font-size:15px; }
dialog.man { background:var(--bg); color:var(--ink); border:1px solid var(--line); border-radius:16px;
             width:min(860px, 94vw); max-height:88vh; padding:0; overflow:hidden; }
dialog.man::backdrop { background:rgba(0,0,0,.65); }
dialog.man .bar { display:flex; justify-content:space-between; align-items:center; gap:12px;
                  padding:10px 16px; background:var(--card); border-bottom:1px solid var(--line); font-size:14px; }
dialog.man .bar button { background:none; border:0; color:var(--soft); font-size:22px; cursor:pointer; line-height:1; }
dialog.man .body { padding:4px 26px 22px; overflow:auto; max-height:calc(88vh - 48px); }
dialog.man h1 { font-size:28px; }
dialog.man h2 { font-size:15px; letter-spacing:.08em; border:0; margin:22px 0 6px; color:var(--accent); }
@media (max-width:860px) {
  .wrap { grid-template-columns:1fr; gap:0; }
  nav.toc { position:static; max-height:none; padding-bottom:0; }
  nav.toc ol { display:none; }
  img[align="right"] { float:none; display:block; margin:0 0 12px; }
}
"""


# The technical manual is in English (design: guide/docs.md). A visitor whose browser
# speaks another of Emkay's languages gets one short note, in that language,
# saying so and that the browser can translate the page.
LANG_NOTE = {
    "da": "Den tekniske manual er på engelsk. Din browser kan oversætte siden – vælg “Oversæt” i browserens menu.",
    "de": "Das Handbuch ist auf Englisch. Dein Browser kann die Seite übersetzen – wähle „Übersetzen“ im Menü des Browsers.",
    "nl": "De handleiding is in het Engels. Je browser kan de pagina vertalen – kies ‘Vertalen’ in het menu van de browser.",
    "fr": "Le manuel est en anglais. Votre navigateur peut traduire la page – choisissez « Traduire » dans son menu.",
    "es": "El manual está en inglés. Tu navegador puede traducir la página: elige «Traducir» en su menú.",
    "ca": "El manual és en anglès. El navegador pot traduir la pàgina: tria «Tradueix» al seu menú.",
    "gl": "O manual está en inglés. O navegador pode traducir a páxina: escolle «Traducir» no seu menú.",
    "eu": "Eskuliburua ingelesez dago. Nabigatzaileak orria itzul dezake: aukeratu «Itzuli» bere menuan.",
    "it": "Il manuale è in inglese. Il browser può tradurre la pagina: scegli «Traduci» nel suo menu.",
    "pt": "O manual está em inglês. O navegador pode traduzir a página – escolha «Traduzir» no menu do navegador.",
}
NOTE_JS = """<script>
(function () {
  var notes = %s;
  var l = (navigator.language || "en").slice(0, 2).toLowerCase();
  var t = notes[l];
  if (!t) return;
  var p = document.createElement("p");
  p.className = "langnote"; p.lang = l; p.textContent = t;
  var m = document.querySelector("main");
  m.insertBefore(p, m.firstChild);
})();
</script>"""



# What the technical manual adds to the manual's look.
CSS += """
.bar { display:inline-block; width:90px; height:8px; border-radius:4px; background:var(--line); vertical-align:middle; overflow:hidden; }
.bar > span { display:block; height:100%; background:#3fb950; }
svg.spark { color:#58a6ff; vertical-align:middle; }
ul.toc { display:flex; flex-wrap:wrap; gap:6px 16px; padding:0; list-style:none; }
details.fold { border:1px solid var(--line); border-radius:10px; margin:6px 0; padding:0 12px; background:var(--card); }
details.fold > summary { padding:8px 0; cursor:pointer; } details.fold[open] > summary { border-bottom:1px solid var(--line); margin-bottom:8px; }
details.fold pre { max-height:480px; overflow:auto; }
input.filter { font:inherit; width:min(420px, 100%); padding:6px 10px; border-radius:8px; border:1px solid var(--line);
  background:var(--card); color:inherit; }
#setopen { font:inherit; font-size:13px; padding:5px 12px; border-radius:8px; border:1px solid var(--line); background:none; color:var(--soft); cursor:pointer; }
.mapnums { margin:4px 0 14px; } .mapnums b { color:var(--ink, inherit); }
.card { display:flex; flex-wrap:wrap; gap:8px; margin:14px 0 18px; }
.card .tile { display:flex; flex-direction:column; min-width:92px; padding:8px 12px; border-radius:12px; text-decoration:none;
  background:var(--card); border:1px solid var(--line); color:var(--soft); }
.card .tile b { font-size:19px; line-height:1.2; color:var(--text, inherit); } .card .tile span { font-size:12px; }
.card .tile.ok { border-color:#3fb950; } .card .tile.ok b { color:#3fb950; }
.card .tile.warn { border-color:#f85149; } .card .tile.warn b { color:#f85149; }
.card .tile.note { border-color:#ffb347; } .card .tile.note b { color:#ffb347; }
.card .tile.none b { font-size:15px; }
ul.says { columns:2; column-gap:28px; font-size:14px; } ul.says li { break-inside:avoid; }
details.clash > summary { color:inherit; } details > summary .meta { margin-left:4px; }
ul.tree, ul.tree ul { list-style:none; padding-left:18px; margin:4px 0; } ul.tree li { margin:2px 0; }
.preview { max-width:460px; margin:12px 0 16px; border:1px solid var(--line); border-radius:14px; background:var(--card); overflow:hidden; }
.preview .ph { padding:8px 14px; font-weight:600; border-bottom:1px solid var(--line); display:flex; justify-content:space-between; }
.preview .ph span { font-weight:400; font-size:12px; color:var(--soft); }
.preview label { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:9px 14px; border-bottom:1px solid var(--line); }
.preview label:last-child { border-bottom:0; } .preview label > span { display:flex; flex-direction:column; }
.preview small { color:var(--soft); font-size:12px; }
.preview input, .preview select { font:inherit; font-size:14px; max-width:180px; background:transparent; color:inherit;
  border:1px solid var(--line); border-radius:8px; padding:3px 8px; }
.preview .toggle { width:38px; height:22px; border-radius:11px; background:var(--line); position:relative; flex:none; }
.preview .toggle::after { content:""; position:absolute; top:3px; left:3px; width:16px; height:16px; border-radius:50%; background:#fff; }
.preview .toggle.on { background:#3fb950; } .preview .toggle.on::after { left:19px; }
button.watch { background:var(--card); color:var(--soft); border:1px solid var(--line); border-radius:999px; padding:1px 11px;
  font:inherit; font-size:13px; cursor:pointer; margin-right:6px; vertical-align:1px; }
button.watch[aria-pressed=true] { border-color:#ffb347; color:#ffb347; }
#watched { margin:16px 0 20px; padding:12px 16px; background:var(--card); border:1px solid var(--line); border-radius:12px; }
#watched h3 { margin:0 0 4px; font-size:17px; } #watched ul { margin:8px 0; padding-left:20px; } #watched li { margin:3px 0; }
#watched button.seen { background:none; border:1px solid var(--line); color:var(--soft); border-radius:8px; padding:3px 12px; cursor:pointer; font:inherit; font-size:13px; }
dialog.mddialog { width:min(920px, 94vw); max-height:88vh; padding:0; border:1px solid var(--line); border-radius:14px;
  background:var(--bg); color:var(--ink); box-shadow:0 24px 70px rgba(0,0,0,.65); overflow:hidden; }
dialog.mddialog::backdrop { background:rgba(5,7,10,.72); backdrop-filter:blur(2px); }
dialog.mddialog .bar { display:flex; gap:16px; align-items:center; padding:10px 16px; background:var(--card);
  border-bottom:1px solid var(--line); font-size:14px; }
dialog.mddialog .bar code { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
dialog.mddialog .bar a { color:var(--accent); text-decoration:none; white-space:nowrap; }
dialog.mddialog .bar button { background:none; border:0; color:var(--muted); font-size:24px; line-height:1; cursor:pointer; padding:0 2px; }
dialog.mddialog .bar button:hover { color:var(--ink); }
dialog.mddialog .body { padding:4px 30px 30px; overflow:auto; max-height:calc(88vh - 48px); }
.mddoc h1 { font-size:28px; } .mddoc h2 { font-size:21px; } .mddoc h3 { font-size:17px; }
.mddoc img { max-width:100%; }
a.doc { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.92em; }
.kind { display:inline-block; font-size:13px; padding:1px 9px; border-radius:999px; background:var(--card);
        border:1px solid var(--line); color:var(--soft); white-space:nowrap; }
p.kinds a { display:inline-block; margin:2px 4px 2px 0; font-size:13px; padding:1px 9px; border-radius:999px;
            background:var(--card); border:1px solid var(--line); color:var(--soft); text-decoration:none; }
p.kinds a.on { border-color:var(--accent); color:var(--ink); }
.mono, td code { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }
.meta { color:var(--muted); font-size:14px; }
.warn { color:#f0b429; } .ok { color:#3ecf8e; }
.ovos { color:var(--muted); }
td.msg { white-space:nowrap; }
.head { display:flex; gap:18px; align-items:center; }
.head img { width:72px; height:72px; border-radius:16px; }
figure.diagram { margin:18px 0 26px; overflow-x:auto; background:var(--code); border:1px solid var(--line);
                 border-radius:14px; padding:12px; }
figure.diagram svg { display:block; }
details { margin:8px 0; } summary { cursor:pointer; color:var(--soft); }
nav.toc .sep { color:var(--muted); font-size:12px; letter-spacing:.12em; margin:16px 10px 4px; }
form.find { margin:0 0 16px; }
form.find input, .bigfind input { width:100%; background:var(--card); border:1px solid var(--line); border-radius:10px;
  color:var(--ink); padding:8px 11px; font:inherit; font-size:14px; }
form.find input:focus, .bigfind input:focus { outline:none; border-color:var(--accent); }
.bigfind input { font-size:18px; padding:11px 14px; }
.hits h2 { display:flex; justify-content:space-between; align-items:baseline; }
.hits h2 small { color:var(--muted); font-size:14px; font-weight:400; }
.hit { padding:9px 0; border-bottom:1px solid var(--line); }
.hit a { font-weight:600; text-decoration:none; }
.hit .where { color:var(--muted); font-size:13px; margin-left:8px; }
.hit p { margin:3px 0 0; font-size:15px; }
.hit mark { background:#1f3a52; color:var(--ink); border-radius:3px; padding:0 2px; }
.more { background:none; border:1px solid var(--line); color:var(--soft); border-radius:10px; padding:6px 12px; margin-top:10px; cursor:pointer; }
@media (max-width:860px) { form.find { display:block; } }
"""


def esc(s):
    return html.escape(str(s if s is not None else ""))


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")


def render(text):
    text = text.replace("../images/", "images/")
    # the README has the site's own pages at their full address (it is read on GitHub and PyPI
    # too, design: guide/readme.md); here they are pages next to it
    text = re.sub(r"\]\(" + re.escape(S["url"]) + r"([^)\s]+)\)", r"](\1)", text)
    text = re.sub(r"\]\((?:\.\./)?README\.md(#[^)]*)?\)", r"](%s\1)" % CONTENTS_PAGE(), text)
    text = re.sub(r'(\]\(|href=")(?:docs/)?(\d\d-[a-z0-9-]+)\.md', r"\1\2.html", text)
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "toc", "md_in_html"],
                             extension_configs={"toc": {"permalink": False}})
    # message names, keys and code must stay as they are when a browser translates the page
    return body.replace("<pre>", '<pre translate="no">').replace("<code>", '<code translate="no">')


def chapters():
    out = []
    for path in sorted((ROOT / "docs").glob("[0-9][0-9]-*.md")):
        title = path.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        out.append((path, path.stem + ".html", title))
    return out


#: the made pages, in the menu after the written chapters
MADE = [("components.html", "Components"), ("bus.html", "Bus messages"),
        ("settings.html", "Settings and configuration"), ("health.html", "Health"), ("ecosystem.html", "The ecosystem")]


# A peek at the code: holding the mouse over a link to a line of code shows that part of the file, as an
# editor does – fetched when asked, from the commit the page was made from (raw.githubusercontent.com allows it)
CSS += """
/* wide view: the whole window for the wide tables and diagrams; the choice is kept */
html.wide .wrap { max-width:none; }
html.wide main { max-width:none; }
button.widen { display:block; width:100%; margin:0 0 14px; padding:6px 10px; border-radius:8px; cursor:pointer;
               background:var(--card); border:1px solid var(--line); color:var(--soft); font:inherit; font-size:14px; text-align:left; }
button.widen:hover { color:var(--ink); border-color:var(--accent); }
button.widen .to-normal, html.wide button.widen .to-wide { display:none; }
html.wide button.widen .to-normal { display:inline; }
@media (max-width:860px) { button.widen { display:none; } }
.peek .card { padding:10px 14px 12px; font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; font-size:14px; line-height:1.5; color:var(--soft); }
.peek .card b { color:var(--ink); font-weight:600; }
.peek .card .row { display:flex; gap:10px; align-items:flex-start; }
.peek .card img { width:40px; height:40px; border-radius:8px; flex:none; }
.peek .card dl { display:grid; grid-template-columns:auto 1fr; gap:2px 12px; margin:8px 0 0; }
.peek .card dt { color:var(--muted); } .peek .card dd { margin:0; }
.peek .card code { font-size:12.5px; }
.peek .card .note { color:var(--muted); font-size:13px; margin-top:8px; }
code[data-m], code[data-s] { cursor:help; }
.peek { position:fixed; z-index:50; width:min(640px, 92vw); background:var(--code); border:1px solid var(--line);
        border-radius:10px; box-shadow:0 12px 40px rgba(0,0,0,.55); font-size:13px; overflow:hidden; }
.peek .head { padding:6px 12px; color:var(--muted); border-bottom:1px solid var(--line); background:var(--card);
              font-family:ui-monospace,SFMono-Regular,Menlo,monospace; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.peek pre { margin:0; padding:8px 0; max-height:320px; overflow:auto; background:none; border:0; border-radius:0; }
.peek .ln { display:block; padding:0 12px; white-space:pre; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; line-height:1.5; }
.peek .ln i { display:inline-block; width:3.2em; color:#4a5566; font-style:normal; user-select:none; }
.peek .ln.at { background:rgba(34,167,240,.14); box-shadow:inset 3px 0 0 var(--accent); }
.peek .k { color:#c792ea; } .peek .s { color:#c3e88d; } .peek .c { color:#5f6f84; font-style:italic; } .peek .n { color:#f78c6c; }
.peek .wait { padding:10px 12px; color:var(--muted); }
"""

PEEK_JS = r"""<script>
(function () {
  // Hold the mouse over something and a little window says more, as an editor does:
  // a line of code, a bus message, a component, a setting – from peek.json, made with the pages –
  // and, read live, a package on PyPI, a commit and a repo's open technical-manual issue on GitHub.
  if (!window.matchMedia || !matchMedia("(hover: hover)").matches) return;   // a phone taps through
  var CODE = /^https:\/\/github\.com\/([^/]+\/[^/]+)\/blob\/([^/]+)\/([^#]+)#L(\d+)$/;
  var COMMIT = /^https:\/\/github\.com\/([^/]+\/[^/]+)\/commit\/([0-9a-f]{7,40})$/;
  var PYPI = /^https:\/\/pypi\.org\/project\/([^/]+)\/?$/;
  var COMP = /(?:^|\/)c-([^/?#]+)\.html(?:#.*)?$/;
  var cache = {}, box = null, showT = 0, hideT = 0, current = null, data = null;

  function esc(t) { return String(t == null ? "" : t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  function once(key, make) { return cache[key] || (cache[key] = make()); }
  function peekData() { return data || (data = fetch("family.json").then(function (r) { return r.json(); })); }
  function when(iso) { try { return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }); } catch (e) { return iso; } }

  // GitHub lets a browser that isn't logged in ask 60 times an hour: say so when it is used up
  function github(url) {
    return once(url, function () {
      return fetch(url, { headers: { Accept: "application/vnd.github+json" } }).then(function (r) {
        if (r.ok) return r.json();
        var left = r.headers.get("x-ratelimit-remaining"), reset = r.headers.get("x-ratelimit-reset");
        if ((r.status === 403 || r.status === 429) && left === "0") {
          delete cache[url];
          var at = reset ? new Date(+reset * 1000).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }) : "";
          throw new Error("GitHub lets a browser that isn't logged in ask 60 times an hour, and this hour's are used up" +
                          (at ? " – more at " + at : "") + ". The link still works.");
        }
        throw new Error("GitHub didn't answer (" + r.status + "). The link still works.");
      });
    });
  }

  // ---- what each kind of thing shows
  var KW = /^(def|class|return|if|elif|else|for|while|in|not|and|or|import|from|as|with|try|except|finally|raise|yield|lambda|pass|break|continue|async|await|None|True|False|self|function|const|let|var|new|this|null|undefined|true|false|export|default|case|switch|typeof|of)$/;
  function paint(line, py) {
    var re = py ? /("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|#.*$|\b\d+(?:\.\d+)?\b|\b[A-Za-z_]\w*\b)/g
                : /("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`|\/\/.*$|\b\d+(?:\.\d+)?\b|\b[A-Za-z_$][\w$]*\b)/g;
    var out = "", last = 0, m;
    while ((m = re.exec(line))) {
      var t = m[0], cls = "";
      if (t[0] === '"' || t[0] === "'" || t[0] === "`") cls = "s";
      else if (t[0] === "#" || t.slice(0, 2) === "//") cls = "c";
      else if (/^\d/.test(t)) cls = "n";
      else if (KW.test(t)) cls = "k";
      out += esc(line.slice(last, m.index)) + (cls ? '<span class="' + cls + '">' + esc(t) + "</span>" : esc(t));
      last = m.index + t.length;
    }
    return out + esc(line.slice(last));
  }
  function code(m) {
    var at = +m[4], path = decodeURIComponent(m[3]), py = /\.py$/.test(path);
    return {
      head: m[1] + " · " + path + ":" + at,
      body: once("raw:" + m[1] + m[2] + m[3], function () {
        return fetch("https://raw.githubusercontent.com/" + m[1] + "/" + m[2] + "/" + m[3]).then(function (r) {
          if (!r.ok) throw new Error("The code can't be read from here – the link opens it on GitHub."); return r.text();
        }).then(function (t) { return t.split("\n"); });
      }).then(function (lines) {
        var from = Math.max(1, at - 4), to = Math.min(lines.length, at + 8), html = "";
        for (var i = from; i <= to; i++)
          html += '<span class="ln' + (i === at ? " at" : "") + '"><i>' + i + "</i>" + paint(lines[i - 1] || "", py) + "</span>";
        return "<pre>" + html + "</pre>";
      })
    };
  }
  function names(list) { return list && list.length ? list.map(function (n) { return "<code>" + esc(n) + "</code>"; }).join(", ") : "–"; }
  function card(html) { return '<div class="card">' + html + "</div>"; }
  function message(name) {
    return { head: "bus message · " + name, body: peekData().then(function (d) {
      var x = d.m[name]; if (!x) return null;
      return card((x.d ? "<b>" + esc(x.d) + "</b>" : '<span class="note">No description yet.</span>') +
        "<dl><dt>Sent by</dt><dd>" + names(x.s) + "</dd><dt>Heard by</dt><dd>" + names(x.h) + "</dd>" +
        (x.k.length ? "<dt>Data</dt><dd>" + names(x.k) + "</dd>" : "") + "</dl>" +
        (x.o ? '<div class="note">An OpenVoiceOS message.</div>' : ""));
    }) };
  }
  function component(name, onHealth) {
    var body = peekData().then(function (d) {
      var x = d.c[name]; if (!x) return null;
      var html = '<div class="row">' + (x.i ? '<img alt="" ' + 'src' + '="' + esc(x.i) + '">' : "") +
        "<div><b>" + esc(name) + "</b> " + '<span class="kind">' + esc(x.k) + "</span><br>" + esc(x.d) + "</div></div>" +
        "<dl>" + (x.v ? "<dt>Version</dt><dd>" + esc(x.v) + "</dd>" : "") +
        "<dt>Messages</dt><dd>" + (x.n || "–") + "</dd><dt>Languages</dt><dd>" + (x.l || "–") + "</dd></dl>";
      if (!onHealth) return card(html);
      // on the Health page: is there an open issue for it?
      return github("https://api.github.com/repos/" + x.f + "/issues?state=open&labels=technical-manual&per_page=5")
        .then(function (issues) {
          var i = (issues || []).filter(function (i) { return !i.pull_request; })[0];
          return card(html + '<div class="note">' + (i
            ? 'Open issue: <b>#' + i.number + "</b> " + esc(i.title) + " – updated " + esc(when(i.updated_at))
            : "No open issue yet – the next night's check makes one.") + "</div>");
        }, function (e) { return card(html + '<div class="note">' + esc(e.message) + "</div>"); });
    });
    return { head: "component · " + name, body: body };
  }
  function setting(key) {
    return { head: "setting · " + key.replace("/", " · "), body: peekData().then(function (d) {
      var x = d.s[key]; if (!x) return null;
      return card((x.l ? "<b>" + esc(x.l) + "</b>" : "") + (x.h ? "<br>" + esc(x.h) : "") +
        "<dl>" + (x.t ? "<dt>Type</dt><dd>" + esc(x.t) + "</dd>" : "") +
        (x.v != null ? "<dt>Default</dt><dd><code>" + esc(JSON.stringify(x.v)) + "</code></dd>" : "") +
        (x.o && x.o.length ? "<dt>Choices</dt><dd>" + names(x.o.map(function (o) { return typeof o === "object" ? (o.value != null ? o.value : JSON.stringify(o)) : o; })) + "</dd>" : "") +
        (x.w ? "<dt>Stored in</dt><dd><code>" + esc(x.w) + "</code></dd>" : "") + "</dl>");
    }) };
  }
  function pypi(pkg) {
    return { head: "PyPI · " + pkg, body: once("pypi:" + pkg, function () {
      return fetch("https://pypi.org/pypi/" + encodeURIComponent(pkg) + "/json").then(function (r) {
        if (r.status === 404) throw new Error("Not on PyPI (yet)."); if (!r.ok) throw new Error("PyPI didn't answer (" + r.status + ").");
        return r.json();
      });
    }).then(function (j) {
      var v = j.info.version, files = (j.releases[v] || [])[0];
      var read = (document.querySelector("a[href*='pypi.org/project/" + pkg + "']") || {}).parentElement;
      var here = read && (read.textContent.match(/\s(\d[\w.\-+]*)\s*$/) || [])[1];
      return card("<b>" + esc(j.info.name) + " " + esc(v) + "</b> on PyPI" +
        (files ? " – released " + esc(when(files.upload_time_iso_8601)) : "") + "<br>" + esc(j.info.summary || "") +
        (here && here !== v ? '<div class="note">This page was made from <code>' + esc(here) + "</code>; PyPI has <code>" + esc(v) + "</code>.</div>" : ""));
    }) };
  }
  function commit(m) {
    return { head: m[1] + " · commit " + m[2].slice(0, 7), body: github("https://api.github.com/repos/" + m[1] + "/commits/" + m[2])
      .then(function (c) {
        var msg = c.commit.message.split("\n"), first = msg.shift(), rest = msg.join("\n").trim();
        return card("<b>" + esc(first) + "</b>" + (rest ? '<div class="note" style="white-space:pre-wrap">' + esc(rest.slice(0, 600)) + "</div>" : "") +
          "<dl><dt>By</dt><dd>" + esc(c.commit.author.name) + "</dd><dt>When</dt><dd>" + esc(when(c.commit.author.date)) + "</dd>" +
          (c.stats ? "<dt>Changed</dt><dd>" + (c.files || []).length + " files, +" + c.stats.additions + " −" + c.stats.deletions + "</dd>" : "") + "</dl>");
      }) };
  }

  // ---- what is under the mouse
  var onHealth = /(^|\/)health\.html$/.test(location.pathname);
  function what(el) {
    var a = el.closest && el.closest("a[href]"), c = el.closest && el.closest("code"), m;
    if (c && c.dataset.s) return { key: "s:" + c.dataset.s, el: c, make: function () { return setting(c.dataset.s); } };
    if (a) {
      var h = a.href;
      if ((m = CODE.exec(h))) return { key: h, el: a, make: function () { return code(m); } };
      if ((m = COMMIT.exec(h))) return { key: h, el: a, make: function () { return commit(m); } };
      if ((m = PYPI.exec(h))) return { key: h, el: a, make: function () { return pypi(decodeURIComponent(m[1])); } };
      if (a.closest("nav") || a.closest(".peek")) return null;
      if ((m = COMP.exec(a.getAttribute("href") || "")) && a.origin === location.origin) {
        var name = decodeURIComponent(m[1]);
        return { key: "c:" + name, el: a, make: function () { return component(name, onHealth && !!a.closest("h2")); } };
      }
    }
    // a bus message: a link to its entry, or its name written in the text
    if (c && !c.closest("pre") && !c.closest(".peek")) {
      var t = c.textContent.trim();
      if (/^[A-Za-z][\w-]*(?:[.:][\w{}-]+)+$/.test(t) && !(a && /(?:^|\/)bus-[^/]*\.html#/.test(a.getAttribute("href") || "") && location.hash.slice(1) === a.hash.slice(1)))
        return { key: "m:" + t, el: c, make: function () { return message(t); }, quiet: true };
    }
    return null;
  }

  function place(el) {
    var r = el.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight;
    box.style.left = Math.min(Math.max(8, r.left), innerWidth - w - 8) + "px";
    box.style.top = (r.bottom + 6 + h > innerHeight ? Math.max(8, r.top - h - 6) : r.bottom + 6) + "px";
  }
  function hide() { if (box) { box.remove(); box = null; current = null; } }
  function show(t) {
    var p = t.make();
    hide(); current = t.key;
    box = document.createElement("div"); box.className = "peek";
    box.innerHTML = '<div class="head">' + esc(p.head) + '</div><div class="wait">Reading…</div>';
    box.addEventListener("mouseenter", function () { clearTimeout(hideT); });
    box.addEventListener("mouseleave", function () { hideT = setTimeout(hide, 250); });
    if (t.quiet) box.style.visibility = "hidden";   // a name that may not be a message: show only when it is
    document.body.appendChild(box); place(t.el);
    var mine = box;
    p.body.then(function (html) {
      if (box !== mine) return;
      if (html == null) { hide(); return; }
      box.querySelector(".wait").outerHTML = html; box.style.visibility = ""; place(t.el);
    }, function (e) {
      if (box !== mine) return;
      box.querySelector(".wait").textContent = e.message; box.style.visibility = ""; place(t.el);
    });
  }
  document.addEventListener("mouseover", function (e) {
    var t = what(e.target);
    if (!t) return;
    clearTimeout(hideT);
    if (t.key === current) return;
    clearTimeout(showT);
    showT = setTimeout(function () { show(t); }, 350);
  });
  document.addEventListener("mouseout", function (e) {
    var t = what(e.target);
    if (!t) return;
    if (e.relatedTarget && t.el.contains(e.relatedTarget)) return;
    clearTimeout(showT);
    if (t.key === current) hideT = setTimeout(hide, 250);
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") hide(); });
  addEventListener("scroll", hide, { passive: true });
})();
</script>"""


def CONTENTS_PAGE():
    """Where the README is shown: the front page – or, where the map is the front page, contents.html."""
    return "contents.html" if S["universe"] else "index.html"


def map_front(fam, n, readme_html):
    """The front page when it is the map: the title, the README's first paragraph, the numbers in a line,
    and the map – the README itself is Contents (contents.html)."""
    h1 = re.search(r"<h1.*?</h1>", readme_html, re.S)
    first = re.search(r"<p>.*?</p>", readme_html[h1.end() if h1 else 0:], re.S)
    nums = (f'<p class="meta mapnums"><b>{n.get("repos", 0)}</b> repos from {n.get("owners", 0)} owners · '
            f'<b>{n.get("skills", 0)}</b> skills and {n.get("plugins", 0)} plugins · <b>{n.get("messages", 0)}</b> bus messages · '
            f'<b>{n.get("languages", 0)}</b> languages · made from the code {esc(fam.made)} · '
            '<a href="contents.html">Contents →</a></p>')
    return (h1.group(0) if h1 else f"<h1>{esc(S['index'])}</h1>") + (first.group(0) if first else "") + nums


def peek_data(fam):
    """The family in one file (family.json): every bus message, component and setting, in short – what the
    pop-ups say, and what Emkay Terminal's explain, Emkay Code and Emkay's x-ray bring along to use offline.
    m: message -> d (what it does), s (sent by), h (heard by), k (data keys), o (OVOS' own), u (its page)
    c: component -> f (owner/repo), d, k (kind), v (version), p (package), i (icon), n (messages), l (languages),
       e (what you can say to it, in English)
    s: component/setting -> l (label), h (hint), t (type), v (default), o (choices), w (stored in)"""
    msgs = {}
    for m in fam.msgs:
        keys, documented = fam.data(m)
        msgs[m] = {"d": fam.description(m) or "", "s": fam.senders(m)[:8], "h": fam.listeners(m)[:8],
                   "k": sorted(set(keys) | set(documented))[:12], "o": 1 if fam.is_ovos(m) else 0,
                   "u": f"bus-{slug(namespace(m))}.html#{slug(m)}"}
    comps, sets = {}, {}
    for name, r in fam.repos.items():
        p = r["pyproject"] or {}
        comps[name] = {"f": r["full"], "d": p.get("summary") or r.get("about") or "", "k": p.get("kind") or "app / tool",
                       "v": p.get("version") or "", "p": p.get("package") or "",
                       "i": f'images/repos/{name}{Path(r["icon"]).suffix}' if r.get("icon") else "",
                       "n": len(set(r["emits"]) | set(r["listens"])), "l": len(r["locale"]["languages"]),
                       "e": r["locale"].get("examples") or []}
        for st in r["settings"]:
            sets[f'{name}/{st["name"]}'] = {"l": st.get("label") or "", "h": st.get("hint") or "", "t": st.get("type") or "",
                                            "v": st.get("default"), "o": (st.get("options") or [])[:12],
                                            "w": st.get("where") or ""}
    return {"made": fam.made, "site": S["url"], "m": msgs, "c": comps, "s": sets}


def page(title, body, here, nav, made_on=None, prev=None, nxt=None):
    def item(name, t):
        cls = ' class="here"' if name == here else ""
        return f'<li><a href="{name}"{cls}>{esc(t)}</a></li>'
    toc = "\n".join(item(n, t) for _, n, t in nav)
    toc += '\n<li class="sep">MADE FROM THE CODE</li>\n' + "\n".join(item(n, t) for n, t in MADE)
    pager = ""
    if prev or nxt:
        pager = '<div class="pager">'
        pager += f'<a href="{prev[1]}"><small>Previous</small>{esc(prev[2])}</a>' if prev else "<span></span>"
        pager += f'<a class="next" href="{nxt[1]}"><small>Next</small>{esc(nxt[2])}</a>' if nxt else "<span></span>"
        pager += "</div>"
    made = f" · made from the code {esc(made_on)}" if made_on else ""
    back = "\n  ".join(f'<a class="back" href="{esc(u)}">{esc(t)}</a>' for u, t in S["back"])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} – {esc(S["title"])}</title>
<meta name="description" content="{esc(S["description"])}">
<meta name="theme-color" content="#05070a">
<link rel="icon" href="{esc(S["icon"])}">
<style>{CSS}</style>
<script>try {{ if (localStorage.getItem("{S['storage']}") === "1") document.documentElement.classList.add("wide"); }} catch (e) {{}}</script>
</head>
<body>
<div class="wrap">
<nav class="toc">
  <a class="brand" href="index.html"><img src="{esc(S["icon"])}" alt="">{esc(S["brand"])}</a>
  <button class="widen" type="button" onclick="var w=document.documentElement.classList.toggle('wide');try{{localStorage.setItem('{S['storage']}',w?'1':'0')}}catch(e){{}}" title="Switch between the normal width and the whole window"><span class="to-wide">⇔ Wide view</span><span class="to-normal">⇥ Normal view</span></button>
  <form class="find" action="search.html" role="search"><input name="q" type="search" placeholder="Search: a message, a repo, a setting…" aria-label="Search the technical manual"></form>
  <ol>{toc}</ol>
  {back}
</nav>
<main>
{body}
{pager}
<footer>Apache-2.0 · made by <a href="https://github.com/{esc(S["made_by"])}">{esc(S["made_by"])}</a> ·
<a href="https://github.com/{esc(S["repo"])}">edit on GitHub</a>{made}</footer>
</main>
</div>
{NOTE_JS % json.dumps(LANG_NOTE, ensure_ascii=False)}
{PEEK_JS}
</body>
</html>
"""


# ----------------------------------------------------------------------------- the family as data

def namespace(msg):
    """ovos.home.panel.rooms -> ovos.home; recognizer_loop:utterance -> recognizer_loop; speak -> speak."""
    if ":" in msg and ("." not in msg or msg.index(":") < msg.index(".")):
        return msg.split(":", 1)[0]
    parts = msg.split(".")
    if parts[0] in ("ovos", "mycroft", "hivemind") and len(parts) > 2:
        return ".".join(parts[:2])
    return parts[0]


def pattern(name):
    """A name with {…} parts as a regex, so ovos.teacher.{tid}.request matches ovos.teacher.math.request."""
    if "{" not in name:
        return None
    return re.compile("^" + re.sub(r"\\\{[^}]*\\\}", r"[^.:]+", re.escape(name)) + "$")


class Family:
    def __init__(self, catalog):
        self.made = catalog["made"]
        self.repos = {r["name"]: r for r in catalog["repos"]}
        self.by_package = {}
        for r in self.repos.values():
            pkg = (r["pyproject"] or {}).get("package")
            if pkg:
                self.by_package[norm(pkg)] = r["name"]
        # message -> {"emits": {repo: [records]}, "listens": {...}, "doc": {...}}
        self.msgs = defaultdict(lambda: {"emits": {}, "listens": {}, "doc": {}})
        for r in self.repos.values():
            for m, recs in r["emits"].items():
                self.msgs[m]["emits"][r["name"]] = recs
            for m, recs in r["listens"].items():
                self.msgs[m]["listens"][r["name"]] = recs
            # a control-panel page's messages are sent by the panel (ovos-control-panel), not the repo
            for m, info in (r.get("controlpanel_sends") or {}).items():
                self.msgs[m]["emits"].setdefault(PANEL, []).append(
                    {"file": info["file"], "line": None, "how": "control panel " + info["how"], "repo": r["name"]})
            doc = r.get("busdoc") or {}
            for side in ("emits", "listens"):
                for m, info in (doc.get(side) or {}).items():
                    self.msgs[m]["doc"][(r["name"], side)] = info if isinstance(info, dict) else {"when": info}
                    if m not in r[side] and pattern(m) is None:
                        self.msgs[m][side].setdefault(r["name"], [])
        # a handler registered as prefix + "learners", where the prefix is the control-panel
        # page's own (ovos-teacher-core for every teacher): heard by that repo, for the pages of
        # itself and of the repos that use it
        for r in self.repos.values():
            for suffix, recs in (r.get("listens_suffix") or {}).items():
                for m, info in self.msgs.items():
                    owners = {x.get("repo") for x in info["emits"].get(PANEL, [])}
                    if m.endswith("." + suffix) and any(
                            o == r["name"] or r["name"] in self.deps(self.repos[o]) for o in owners if o):
                        info["listens"].setdefault(r["name"], []).extend(recs)
                        r["listens"].setdefault(m, list(recs))
        # the message spec's pages (OVOS Atlas): a message one of them describes has that description,
        # also when the page isn't any one repo's
        for page, doc in (catalog.get("spec") or {}).items():
            for side in ("emits", "listens"):
                for m, info in (doc.get(side) or {}).items():
                    if m in self.msgs:
                        self.msgs[m]["doc"].setdefault(("message_spec/" + page, side), info)
        # ovos-spec-tools: the topics OpenVoiceOS' specifications define, and their Mycroft-era names, which
        # ovos-bus-client bridges while running (sent as "speak", heard as "ovos.utterance.speak" too)
        st = catalog.get("spectools") or {}
        self.spec_topics = st.get("topics") or {}
        self.modern = {k: v["topic"] for k, v in (st.get("migration") or {}).items()}
        self.legacy = {v: k for k, v in self.modern.items()}
        for m in list(self.msgs):
            info = self.spec_of(m)
            if info and info.get("about"):
                self.msgs[m]["doc"].setdefault(("ovos-spec-tools", "emits"), {"about": info["about"]})
        # OpenVoiceOS' release channels (stable, testing, alpha): the version range each installs
        self.channels = catalog.get("channels") or {}
        # the bridge between the two names is ovos-bus-client 2.x, which reads ovos-spec-tools' migration
        # map: a channel that installs ovos-spec-tools has it, the others speak only the Mycroft-era names
        self.bridged = {c: "ovos-spec-tools" in info["pins"] for c, info in self.channels.items()}
        # names with {…} in the code: let concrete names count for them, and the other way round
        self.patterns = [(pattern(m), m) for m in list(self.msgs) if pattern(m)]

    def channels_of(self, r):
        """{channel: version range} for the channels that install this repo's package."""
        pkg = (r["pyproject"] or {}).get("package")
        if not pkg:
            return {}
        return {c: info["pins"][norm(pkg)] for c, info in self.channels.items() if norm(pkg) in info["pins"]}

    def counterpart(self, m):
        """The other name ovos-bus-client gives a message: "speak" <-> "ovos.utterance.speak",
        "<skill_id>:stop" -> "<skill_id>.stop" (ovos-spec-tools' migration_counterpart)."""
        if m in self.modern:
            return self.modern[m]
        if m in self.legacy:
            return self.legacy[m]
        x = re.fullmatch(r"(.+):stop", m)
        return x.group(1) + ".stop" if x and self.spec_topics else None

    def name_pairs(self, r):
        """Each Mycroft-era / ovos.* pair the repo uses, per side:
        [{"old", "new", "side", "state", "verdict"}], where state is "old" (only the old name),
        "both" or "new" (only the ovos.* name), and verdict is name_verdict()'s."""
        out = []
        if r["name"] in ("ovos-bus-client", "ovos-spec-tools"):    # the bridge itself names both, by design
            return out
        bridged = self.brings_bridge(r) or self.bridged.get("stable", False)
        for side in ("emits", "listens"):
            have = set(r[side])
            pairs = {(m, self.modern[m]) for m in have if m in self.modern} | \
                    {(self.legacy[m], m) for m in have if m in self.legacy}
            for old, new in sorted(pairs):
                state = "both" if old in have and new in have else ("old" if old in have else "new")
                out.append({"old": old, "new": new, "side": side, "state": state,
                            "verdict": name_verdict(side, state, bridged)})
        return out

    @staticmethod
    def brings_bridge(r):
        """A repo that needs ovos-spec-tools installs only where the bridge is (OpenVoiceOS' own
        alpha-line packages do): for it the ovos.* names are ready today."""
        return any(re.match(r"ovos[-_.]spec[-_.]tools\b", x, re.I) for x in ((r["pyproject"] or {}).get("requires") or []))

    def spec_of(self, m):
        """{"name", "spec", "about"} of a topic ovos-spec-tools names (also by its legacy name), or None."""
        if m in self.spec_topics:
            return self.spec_topics[m]
        if m in self.modern and self.modern[m] in self.spec_topics:
            return self.spec_topics[self.modern[m]]
        return None

    def is_ovos(self, m):
        """OpenVoiceOS' own message (described in its message spec): by its prefix, unless a
        family repo's bus.yaml says `owner: emkay` (an Emkay message under an OVOS-like name).
        Never, where the whole of OpenVoiceOS is read (site.yaml: outside: false)."""
        if not S["outside"]:
            return False
        if self.spec_of(m):
            return True
        if any(info.get("owner") == "emkay" for info in self.msgs[m]["doc"].values()):
            return False
        return m.startswith(OVOS_PREFIXES) or m in ("speak", "stop")

    def senders(self, m, bridged=True):
        out = set(self.msgs[m]["emits"])
        c = self.counterpart(m) if bridged else None
        if c in self.msgs:
            out |= set(self.senders(c, False))
        # <message>.response comes from whoever hears <message>, also when a wrapper answers
        if m.endswith(".response") and not out:
            out = {x for x in self.listeners(m[:-len(".response")], bridged) if x != PANEL}
        for rx, p in self.patterns:
            if rx.match(m):
                out |= set(self.msgs[p]["emits"])
        return sorted(out)

    def listeners(self, m, bridged=True):
        out = set(self.msgs[m]["listens"])
        c = self.counterpart(m) if bridged else None
        if c in self.msgs:
            out |= set(self.listeners(c, False))
        for rx, p in self.patterns:
            if rx.match(m):
                out |= set(self.msgs[p]["listens"])
        return sorted(out)

    def description(self, m, repo=None, side=None):
        docs = self.msgs[m]["doc"]
        # a request (it has an answer) is best said by the one that answers it; an event by its sender
        request = (m + ".response") in self.msgs or any(isinstance(i, dict) and i.get("reply") for i in docs.values())
        first = "listens" if request else "emits"
        order = ([(repo, side)] if repo else []) + [k for k in docs if k[1] == first] + list(docs)
        for k in order:
            info = docs.get(k)
            if info:
                text = info.get("when") or info.get("does") or info.get("about")
                if text and not str(text).startswith("TODO"):
                    return str(text)
        return None

    def data(self, m):
        keys = set()
        for recs in self.msgs[m]["emits"].values():
            for r in recs:
                keys |= set(r.get("data") or [])
        documented = {}
        for info in self.msgs[m]["doc"].values():
            if isinstance(info.get("data"), dict):
                documented.update(info["data"])
        return sorted(keys), documented

    def deps(self, r):
        out = []
        for req in (r["pyproject"] or {}).get("requires") or []:
            name = norm(re.split(r"[<>=!~;\[ ]", req, maxsplit=1)[0])
            if name in self.by_package and self.by_package[name] != r["name"]:
                out.append(self.by_package[name])
        return sorted(set(out))

    def used_by(self, name):
        return sorted(n for n, r in self.repos.items() if name in self.deps(r))


def norm(pkg):
    return re.sub(r"[-_.]+", "-", pkg.lower())


# ----------------------------------------------------------------------------- diagrams

def diagram(columns, edges, heads=None):
    """Columns of boxes joined by lines, as plain SVG (no library, nothing loaded).

    columns: [[(label, href or None, style), …], …]   style: "repo", "msg", "ovos", "me"
    edges:   [((col, row), (col, row)), …] between neighbouring columns
    """
    if not any(columns):
        return ""
    ch, row_h, box_h, gap, pad = 7.2, 30, 22, 46, 10
    widths = [max([len(lbl) for lbl, _, _ in col] + [len(h) for h in (heads or [])[i:i + 1]] + [6]) * ch + 18
              for i, col in enumerate(columns)]
    xs, x = [], pad
    for w in widths:
        xs.append(x)
        x += w + gap
    rows = max(len(c) for c in columns)
    top = 26 if heads else pad
    height = top + rows * row_h + pad
    width = x - gap + pad
    fill = {"repo": "#141b24", "me": "#0c2a40", "msg": "#0c1118", "ovos": "#0c1118"}
    stroke = {"repo": "#2b3a4c", "me": "#22a7f0", "msg": "#232c38", "ovos": "#232c38"}
    ink = {"repo": "#ffffff", "me": "#ffffff", "msg": "#c7d0dc", "ovos": "#8a96a8"}

    def ypos(ci, ri):
        off = (rows - len(columns[ci])) * row_h / 2
        return top + off + ri * row_h

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
           f'viewBox="0 0 {width:.0f} {height:.0f}" font-family="ui-monospace,Menlo,monospace" font-size="12">']
    for (c1, r1), (c2, r2) in edges:
        if c1 > c2:
            (c1, r1), (c2, r2) = (c2, r2), (c1, r1)
        x1, y1 = xs[c1] + widths[c1], ypos(c1, r1) + box_h / 2
        x2, y2 = xs[c2], ypos(c2, r2) + box_h / 2
        mx = (x1 + x2) / 2
        out.append(f'<path d="M{x1:.0f},{y1:.0f} C{mx:.0f},{y1:.0f} {mx:.0f},{y2:.0f} {x2:.0f},{y2:.0f}" '
                   f'fill="none" stroke="#22a7f0" stroke-opacity=".45" stroke-width="1.2"/>')
    for i, h in enumerate(heads or []):
        out.append(f'<text x="{xs[i] + 2:.0f}" y="16" fill="#8a96a8" font-family="system-ui,sans-serif" '
                   f'font-size="11" letter-spacing="1">{esc(h.upper())}</text>')
    for ci, col in enumerate(columns):
        for ri, (lbl, href, style) in enumerate(col):
            y = ypos(ci, ri)
            box = (f'<rect x="{xs[ci]:.0f}" y="{y:.0f}" width="{widths[ci]:.0f}" height="{box_h}" rx="6" '
                   f'fill="{fill[style]}" stroke="{stroke[style]}"/>'
                   f'<text x="{xs[ci] + 9:.0f}" y="{y + 15:.0f}" fill="{ink[style]}">{esc(lbl)}</text>')
            out.append(f'<a href="{esc(href)}">{box}</a>' if href else box)
    out.append("</svg>")
    return '<figure class="diagram">' + "".join(out) + "</figure>"


def flow_diagram(fam, msgs, centre=None, limit=40):
    """senders → messages → listeners, for a namespace (or one repo: centre is that repo)."""
    msgs = list(msgs)[:limit]
    senders = sorted({s for m in msgs for s in fam.senders(m)})
    listeners = sorted({l for m in msgs for l in fam.listeners(m)})
    href = lambda n: None if n.startswith("(") else f"c-{n}.html"
    left = [(s, href(s), "me" if s == centre else "repo") for s in senders]
    mid = [(m, f"bus-{slug(namespace(m))}.html#{slug(m)}", "ovos" if fam.is_ovos(m) else "msg") for m in msgs]
    right = [(l, f"c-{l}.html", "me" if l == centre else "repo") for l in listeners]
    edges = []
    for mi, m in enumerate(msgs):
        for s in fam.senders(m):
            edges.append(((0, senders.index(s)), (1, mi)))
        for l in fam.listeners(m):
            edges.append(((1, mi), (2, listeners.index(l))))
    if not left:
        left = [(f"(none in {S['family']})", None, "ovos")]
    if not right:
        right = [(f"(none in {S['family']})", None, "ovos")]
    return diagram([left, mid, right], edges, ["sent by", "message", "heard by"])


def repo_diagram(fam, r, limit=30):
    """Who sends what this repo hears → [repo] → what it sends → who hears it."""
    name = r["name"]
    heard = sorted(r["listens"])[:limit]
    sent = sorted(r["emits"])[:limit]
    if not heard and not sent:
        return ""
    src = sorted({s for m in heard for s in fam.senders(m) if s != name})
    dst = sorted({l for m in sent for l in fam.listeners(m) if l != name})
    col = lambda ms: [(m, f"bus-{slug(namespace(m))}.html#{slug(m)}", "ovos" if fam.is_ovos(m) else "msg") for m in ms]
    cols = [[(s, None if s.startswith("(") else f"c-{s}.html", "repo") for s in src], col(heard), [(name, None, "me")], col(sent),
            [(d, f"c-{d}.html", "repo") for d in dst]]
    edges = []
    for mi, m in enumerate(heard):
        edges.append(((1, mi), (2, 0)))
        for s in fam.senders(m):
            if s in src:
                edges.append(((0, src.index(s)), (1, mi)))
    for mi, m in enumerate(sent):
        edges.append(((2, 0), (3, mi)))
        for d in fam.listeners(m):
            if d in dst:
                edges.append(((3, mi), (4, dst.index(d))))
    return diagram(cols, edges, ["sent by", "hears", "", "sends", "heard by"])


def gh_link(r, f, line=None):
    url = f"{GH}{r['full']}/blob/{r.get('commit') or r.get('branch') or 'main'}/{f}"
    return url + (f"#L{line}" if line else "")


def where(r, recs, n=3):
    out = []
    for rec in recs[:n]:
        if rec.get("file"):
            label = f"{rec['file']}:{rec['line']}" if rec.get("line") else rec["file"]
            out.append(f'<a href="{esc(gh_link(r, rec["file"], rec.get("line")))}"><code>{esc(label)}</code></a>')
    if len(recs) > n:
        out.append(f'<span class="meta">+{len(recs) - n}</span>')
    return " ".join(out) or f'<span class="meta">{esc(S["no_code"])}</span>'


def repo_link(n):
    return f'<span class="meta">{esc(n)}</span>' if n.startswith("(") else f'<a href="c-{n}.html">{esc(n)}</a>'


def links(names, here=None):
    return ", ".join(repo_link(n) for n in names if n != here) or '<span class="meta">–</span>'


def msg_link(fam, m):
    cls = ' class="ovos"' if fam.is_ovos(m) else ""
    return f'<a{cls} href="bus-{slug(namespace(m))}.html#{slug(m)}"><code>{esc(m)}</code></a>'


def component_page(fam, r):
    p = r["pyproject"] or {}
    name = r["name"]
    icon = f'<img src="images/repos/{esc(name)}{Path(r["icon"]).suffix}" alt="">' if r.get("icon") else ""
    summary = p.get("summary") or r.get("about") or r.get("readme_first") or ""
    b = [f'<div class="head">{icon}<div><h1>{esc(name)}</h1>'
         + (f'<button type="button" class="watch" data-w="{esc(name)}">☆ Watch</button> ' if S["history"] else "") +
         f'<span class="kind">{esc(p.get("kind"))}</span> <span class="meta">{esc(r["full"])}'
         f'{" · " + esc(p.get("version")) if p.get("version") else ""}</span></div></div>',
         f"<p>{esc(summary)}</p>"]
    issues = [h for h in health(fam) if h["repo"] == name]
    chk = channel_check(fam, r)
    b += report_card(fam, r, issues, chk)
    if r.get("why"):
        b.append(f"<blockquote><p>Outside emkay-voice: {esc(r['why'])}</p></blockquote>")
    deeper = S["deeper"].get(r.get("family") or "")
    if deeper:
        b.append(f'<blockquote><p>More about it: <a href="{esc(deeper.format(name=name))}">{esc(deeper.format(name=name))}</a></p></blockquote>')

    rows = [("Repo", f'<a href="{GH}{esc(r["full"])}">{esc(r["full"])}</a> · read at '
                     f'<a href="{GH}{esc(r["full"])}/commit/{esc(r.get("commit"))}"><code>{esc((r.get("commit") or "")[:7])}</code></a>'
                     f' ({esc(r.get("date"))})')]
    if p.get("package"):
        py = r.get("pypi") or {}
        rows.append(("Package", f'<a href="https://pypi.org/project/{esc(p["package"])}/"><code>{esc(p["package"])}</code></a>'
                                f'{" " + esc(p["version"]) if p.get("version") else ""}'
                                + (f' · on PyPI: stable <code>{esc(py.get("stable"))}</code>, newest <code>{esc(py.get("latest"))}</code>'
                                   if py.get("on") else (' · <span class="warn">not on PyPI</span>' if py else "")
                                   ) + ' – <a href="#channels">more</a>'))
    if fam.channels:
        chans = fam.channels_of(r)
        rows.append(("OVOS channels", " · ".join(
            f'<a href="{esc(fam.channels[c]["url"])}">{esc(c)}</a> <code>{esc(chans[c])}</code>' if c in chans
            else f'<span class="meta">not in {esc(c)}</span>' for c in fam.channels)
            + ('<br><span class="meta">What an OpenVoiceOS install on each channel gets (its constraints file); '
               "the version above is the repo's own, today.</span>" if chans else "")))
    for group, eps in sorted((p.get("entry_points") or {}).items()):
        rows.append(("Entry point", f"<code>{esc(group)}</code>: " + ", ".join(
            f"<code>{esc(k)}</code> → <code>{esc(v)}</code>" for k, v in sorted(eps.items())) if eps else f"<code>{esc(group)}</code>"))
    if p.get("python"):
        rows.append(("Python", f"<code>{esc(p['python'])}</code>"))
    if p.get("license"):
        rows.append(("Licence", esc(p["license"])))
    deps = fam.deps(r)
    if deps or fam.used_by(name):
        rows.append(("Dependencies", f'built on {len(deps)}, used by {len(fam.used_by(name))} in {S["the_family"]} – '
                                     '<a href="#dependencies">below</a>'))
    loc = r["locale"]
    translate = localize_url(r)
    if loc["languages"] or translate:
        rows.append(("Languages", (f'{len(loc["languages"])}: ' + ", ".join(f"<code>{esc(l)}</code>" for l in loc["languages"])
                                   if loc["languages"] else "") +
                     (f'{" · " if loc["languages"] else ""}<a href="{esc(translate)}">translated on OVOS Localize</a>'
                      if translate else "")))
    rows.append(("Code read", f'{r["files"]["python"]} Python files, {r["files"]["js"]} JavaScript files'))
    src = r.get("busdoc_from")
    if src:
        rows.append(("Described in", f'OpenVoiceOS\' message spec: <a href="{esc(src["url"])}">{esc(src["page"])}</a>' +
                     (" and the repo's own <code>docs/bus.yaml</code>" if src["own"] else "")))
    else:
        rows.append((S["doc"] if S["outside"] else "Described in",
                     ('<span class="ok">yes</span>' if S["outside"] else "its own <code>docs/bus.yaml</code>")
                     if r.get("busdoc") and not r["busdoc"].get("error")
                     else f'<span class="warn">{"broken: " + esc(r["busdoc"]["error"]) if r.get("busdoc") else "missing"}</span>'))
    b.append("<table>" + "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows) + "</table>")

    d = repo_diagram(fam, r)
    if d:
        b.append("<h2 id=\"diagram\">Bus messages at a glance</h2>" + d)
    b += bus_tables(fam, r)
    b += migration(fam, r)
    b += channel_section(fam, r, chk)
    b += dependencies(fam, r)
    b += settings_tables(r)
    b += intents_table(r)
    b += sentences_section(fam, r)
    b += contracts(r)
    if issues:
        b.append('<h2 id="health">Health</h2><ul>' + "".join(
            f'<li class="warn">{esc(h["what"])}: {h["html"]}</li>' for h in issues) + "</ul>")
    b += recent_changes(fam, r)
    if S.get("api"):
        b += badges_section(r)
    if S["history"]:
        b.append(WATCH_JS % {"store": S["storage"]})
    return "\n".join(b)


_DEPS = {}


def dep_maps(fam):
    """{repo: what it is built on} and {repo: what is built on it}, in the family, made once."""
    if id(fam) not in _DEPS:
        on = {n: fam.deps(r) for n, r in fam.repos.items()}
        by = defaultdict(list)
        for n, ds in on.items():
            for d in ds:
                by[d].append(n)
        _DEPS[id(fam)] = (on, {k: sorted(v) for k, v in by.items()})
    return _DEPS[id(fam)]


def reach(start, graph):
    """Everything start leads to in graph, through any number of steps (start itself not counted)."""
    seen, todo = set(), list(graph.get(start, []))
    while todo:
        x = todo.pop()
        if x not in seen and x != start:
            seen.add(x)
            todo += graph.get(x, [])
    return seen


def dependencies(fam, r):
    """What a repo is built on and what is built on it, directly and through others (pyproject.toml)."""
    on, by = dep_maps(fam)
    name = r["name"]
    p = r["pyproject"] or {}
    built, users = on.get(name, []), by.get(name, [])
    wanted, others = {}, []
    for req in p.get("requires") or []:
        key = norm(re.split(r"[<>=!~;\[ ]", req, maxsplit=1)[0])
        if key in fam.by_package:
            wanted[fam.by_package[key]] = req[len(re.split(r"[<>=!~;\[ ]", req, maxsplit=1)[0]):].strip()
        else:
            others.append(req)
    if not (built or users or others):
        return []
    deep_on = sorted(reach(name, on) - set(built))
    deep_by = sorted(reach(name, by) - set(users))
    b = ['<h2 id="dependencies">Dependencies</h2>',
         f"<p>What {esc(name)} is built on and what is built on it in {S['the_family']}, read from the repos' "
         "<code>pyproject.toml</code> (or <code>setup.py</code>)."
         + (f' <a href="index.html#map={esc(name)}&amp;view=deps">See it on the map →</a>' if S["universe"] else "") + "</p>"]
    if built or users:
        limit = 30
        cols = [[(d, f"c-{d}.html", "repo") for d in built[:limit]], [(name, None, "me")],
                [(u, f"c-{u}.html", "repo") for u in users[:limit]]]
        edges = [((0, i), (1, 0)) for i in range(len(cols[0]))] + [((1, 0), (2, i)) for i in range(len(cols[2]))]
        b.append(diagram(cols, edges, ["built on", "", "used by"]))
        if len(built) > limit or len(users) > limit:
            b.append(f'<p class="meta">The diagram shows {limit} of each; all of them are below.</p>')
    rows = []

    def more(items, what):
        if not items:
            return ""
        return (f'<details><summary>{len(items)} {what}</summary>{links(items)}</details>')

    if built:
        rows.append(("Built on", "<br>".join(
            f'<a href="c-{esc(d)}.html">{esc(d)}</a>' + (f" <code>{esc(wanted[d])}</code>" if wanted.get(d) else "")
            for d in built)))
    if deep_on:
        rows.append(("… and through them", more(deep_on, "more it needs, through what it is built on")))
        rows.append(("Step by step", f'<details><summary>unfold what it is built on</summary>{dep_tree(fam, name, on)}</details>'))
    if users:
        rows.append(("Used by", more(users, "repos built on it") if len(users) > 12 else links(users)))
    if deep_by:
        rows.append(("… and through them", more(deep_by, "more repos built on it through others – a change here can reach them")))
        rows.append(("Step by step", f'<details><summary>unfold what is built on it</summary>{dep_tree(fam, name, by, 4)}</details>'))
    if others:
        rows.append(("Outside " + S["the_family"], ", ".join(f"<code>{esc(x)}</code>" for x in others)))
    b.append("<table>" + "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows) + "</table>")
    return b


# ----------------------------------------------------------------------------- each repo, closer

def vkey(v):
    """A version as something to compare (PEP 440, enough of it): release padded, then a/b/rc/final/post."""
    m = re.match(r"v?(\d+(?:\.\d+)*)(?:[-_.]?(a|alpha|b|beta|rc|c|dev|post)[-_.]?(\d*))?", str(v).strip().lower())
    if not m:
        return None
    rel = tuple(int(x) for x in m.group(1).split("."))[:6]
    rel = rel + (0,) * (6 - len(rel))
    tag, n = m.group(2), int(m.group(3) or 0)
    rank = {"dev": -1, "a": 0, "alpha": 0, "b": 1, "beta": 1, "rc": 2, "c": 2, "post": 4}.get(tag, 3)
    return rel + (rank, n)


def spec_ok(key, spec):
    """Does a version (vkey) meet a requirement such as ">=1.0,<2.0"? None when it cannot be read."""
    for part in [x.strip() for x in str(spec).split(",") if x.strip()]:
        m = re.match(r"(~=|==|!=|>=|<=|>|<|===)\s*(.+)", part)
        if not m:
            return None
        op, raw = m.groups()
        if raw.endswith(".*"):
            want = vkey(raw[:-2])
            if want is None:
                return None
            n = len(raw[:-2].split("."))
            same = key[:n] == want[:n]
            if (op == "==" and not same) or (op == "!=" and same):
                return False
            continue
        want = vkey(raw)
        if want is None:
            return None
        if op == "~=":
            n = max(len(raw.split(".")) - 1, 1)
            if not (key >= want and key[:n] == want[:n]):
                return False
            continue
        ok = {"==": key == want, "===": key == want, "!=": key != want, ">=": key >= want, "<=": key <= want,
              ">": key > want, "<": key < want}[op]
        if not ok:
            return False
    return True


def ranges_meet(a, b):
    """Can one version meet both requirements? Tried on every bound either names, and just below and above it."""
    keys = [vkey(x) for x in re.findall(r"[\d][\w.]*", f"{a},{b}")]
    keys = [k for k in keys if k]
    tries = [(0,) * 6 + (3, 0), (999,) * 6 + (3, 0)]
    for k in keys:
        tries += [k, k[:6] + (-2, 0), k[:6] + (4, 99), k[:5] + (k[5] + 1, 3, 0)]
    for k in tries:
        if spec_ok(k, a) is not False and spec_ok(k, b) is not False:
            return True
    return False


def split_req(req):
    """("ovos-utils", ">=0.5,<1.0") from "ovos-utils>=0.5,<1.0; python_version>'3.8'"."""
    req = req.split(";")[0]
    name = re.split(r"[<>=!~\[ ]", req, maxsplit=1)[0].strip()
    rest = re.sub(r"\[.*?\]", "", req[len(name):]).strip().strip("()").strip()
    return norm(name), rest


def pypi_state(r):
    """Today's code next to PyPI: (state, text). state: ok, unreleased, behind, missing, unknown, None."""
    p = r["pyproject"] or {}
    if not p.get("package"):
        return None, ""
    py = r.get("pypi")
    if not py:
        return "unknown", "PyPI could not be asked"
    if not py.get("on"):
        return "missing", "not on PyPI – it can't be installed with pip"
    mine, latest = vkey(p.get("version") or ""), vkey(py.get("latest") or "")
    if not mine or not latest:
        return "ok", f'on PyPI: {py.get("stable")}'
    if mine > latest:
        return "unreleased", f'today\'s code ({p["version"]}) is newer than PyPI\'s newest ({py["latest"]}) – not released yet'
    if mine < latest:
        return "behind", f'PyPI has {py["latest"]}, newer than the version in the code ({p["version"]})'
    return "ok", f'today\'s code is released ({py["latest"]})'


def channel_check(fam, r):
    """For each OpenVoiceOS channel: is the package in it, is today's version inside its range, and can the
    repo's own requirements be installed next to the versions the channel pins? {channel: {...}}"""
    out = {}
    if not fam.channels:
        return out
    p = r["pyproject"] or {}
    mine = vkey(p.get("version") or "")
    own = fam.channels_of(r)
    for c, info in fam.channels.items():
        pins = info["pins"]
        clash = []
        for req in p.get("requires") or []:
            pkg, want = split_req(req)
            if want and pkg in pins and not ranges_meet(want, pins[pkg]):
                clash.append((pkg, want, pins[pkg]))
        where = None
        if c in own and mine:
            ok = spec_ok(mine, own[c])
            if ok is False:
                low = re.search(r">=?\s*([\w.]+)", own[c])
                where = "older" if low and vkey(low.group(1)) and mine < vkey(low.group(1)) else "newer"
            elif ok:
                where = "inside"
        out[c] = {"in": c in own, "range": own.get(c), "where": where, "clash": clash}
    return out


def channel_section(fam, r, chk):
    """Version drift and installability, one row a channel."""
    if not chk and not (r["pyproject"] or {}).get("package"):
        return []
    p = r["pyproject"] or {}
    word = {"inside": '<span class="ok">today\'s version is inside</span>',
            "newer": '<span class="note">today\'s version is newer – the channel has not caught up</span>',
            "older": '<span class="warn">today\'s version is older than the channel asks for</span>'}
    rows = []
    py, state = r.get("pypi") or {}, pypi_state(r)
    if state[0]:
        cls = {"ok": "ok", "unreleased": "note", "behind": "note", "missing": "warn"}.get(state[0], "meta")
        cell = f'<span class="{cls}">{esc(state[1])}</span>'
        if py.get("on"):
            cell = (f'stable <code>{esc(py.get("stable"))}</code>' + (f' ({esc(py["date"])})' if py.get("date") else "")
                    + (f' · newest, pre-releases too <code>{esc(py.get("latest"))}</code>' if py.get("latest") != py.get("stable") else "")
                    + "<br>" + cell)
        src = ("OVOS Klondike Mercantile, which asks PyPI every three hours" if py.get("from") == "klondike"
               else "PyPI, tonight")
        pkg = (r["pyproject"] or {}).get("package")
        rows.append((f'<a href="https://pypi.org/project/{esc(pkg)}/">PyPI</a>',
                     cell + f'<br><span class="meta">From {src}.</span>'))
    for c, x in chk.items():
        first = (f'installs <code>{esc(x["range"])}</code> · ' + word.get(x["where"], "")) if x["in"] \
            else '<span class="meta">does not install it</span>'
        if x["clash"]:
            ahead = x["where"] == "newer" or not x["in"]
            first += ("<br><span class=\"meta\">Today's code needs newer versions than the channel has – it can move "
                      "there when they do:</span>" if ahead else
                      "<br><span class=\"meta\">Held back: the range lets today's version in, but what it asks for doesn't "
                      "fit the channel's pins, so an install gets an older release from the range:</span>") + "<br>" + "<br>".join(
                f'<span class="note">↑ needs <code>{esc(pkg)}{esc(want)}</code>, '
                f'the channel pins <code>{esc(pin)}</code></span>' for pkg, want, pin in x["clash"])
        elif p.get("requires"):
            first += '<br><span class="ok">✓ its requirements fit the channel\'s pins</span>'
        rows.append((f'<a href="{esc(fam.channels[c]["url"])}">{esc(c)}</a>', first))
    return ['<h2 id="channels">Released, and on OpenVoiceOS\' channels</h2>',
            f'<p>Today\'s version{" <code>" + esc(p["version"]) + "</code>" if p.get("version") else ""} next to what '
            "each channel's constraints file installs, and whether what it asks for in <code>pyproject.toml</code> "
            "can be installed next to the versions that channel pins (checked on the version numbers alone).</p>",
            "<table>" + "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows) + "</table>"]


def name_verdict(side, state, bridged):
    """How a repo's use of one Mycroft-era / ovos.* pair stands: "ok", "move" (change it now) or "wait"
    (works today, but only where the bridge is). While stable has no bridge: hear both names, send the old
    one (the bridge sends the ovos.* name for it where there is one). Once stable has it: the ovos.* name."""
    if bridged:
        return "ok" if state == "new" or (side == "listens" and state == "both") else "move"
    if side == "listens":
        return {"both": "ok", "old": "move", "new": "wait"}[state]
    return {"old": "ok", "both": "wait", "new": "wait"}[state]


NAME_STATE = {"old": "old name only", "both": "both names", "new": "ovos.* name only"}
NAME_VERDICT = {"ok": ("ok", "✓ ready"), "move": ("note", "change"), "wait": ("note", "waits for stable")}


def names_todo(pairs):
    return [p for p in pairs if p["verdict"] != "ok"]


def bridge_line(fam):
    """Which channels have ovos-bus-client's bridge between the two names, in a sentence."""
    if not fam.bridged:
        return ""
    yes = [c for c, b in fam.bridged.items() if b]
    no = [c for c, b in fam.bridged.items() if not b]
    if not no:
        return "Every channel has the bridge. "
    return (f"Today {', '.join(yes) or 'no channel'} has the bridge (ovos-bus-client 2.x with ovos-spec-tools), "
            f"{', '.join(no)} not: there a message is heard only by the name it was sent with. ")


def migration(fam, r):
    """The message pairs with a Mycroft-era and an ovos.* name it uses, how, and whether that is ready."""
    pairs = fam.name_pairs(r)
    if not pairs:
        return []
    todo = names_todo(pairs)

    def link(m):
        return msg_link(fam, m) if m in fam.msgs else "<code>" + esc(m) + "</code>"
    rows = "".join(
        f'<tr><td>{link(p["old"])}</td><td>{link(p["new"])}</td><td>{"sends" if p["side"] == "emits" else "hears"}</td>'
        f'<td>{NAME_STATE[p["state"]]}</td><td><span class={NAME_VERDICT[p["verdict"]][0]}>{NAME_VERDICT[p["verdict"]][1]}</span></td>'
        f'<td>{esc((fam.spec_of(p["old"]) or {}).get("spec") or "")}</td></tr>' for p in pairs)
    own = fam.brings_bridge(r)
    stable = fam.bridged.get("stable", False) or own
    rule = (("It needs ovos-spec-tools, so it runs only where the bridge is. " if own else "") +
            "Ready means: hears the ovos.* name, and sends it." if stable else
            "Ready means, until stable has the bridge: <b>hears both names</b> (on a bus with the bridge "
            "ovos-bus-client runs the handler once), and <b>sends the old name</b> (the bridge sends the ovos.* "
            "name for it). Sending only the ovos.* name, or hearing only it, works only where the bridge is.")
    return ['<h2 id="migration">The ovos.* names</h2>',
            f"<p>OpenVoiceOS' specifications give {len(pairs)} of the messages it uses a new <code>ovos.*</code> name "
            f"(ovos-spec-tools' migration map). {bridge_line(fam)}{rule}</p>",
            f"<p>{'All ready.' if not todo else f'{len(todo)} to look at.'}</p>",
            "<table><tr><th>Old name</th><th>New name</th><th></th><th>Uses</th><th></th><th>Spec</th></tr>"
            f"{rows}</table>"]


#: every skill's sentences, unfolded once: {repo: {intent: [sentence, …]}} and {sentence: {(repo, intent)}}
_SENT = {}
PER_TEMPLATE, PER_INTENT = 300, 3000


def sentence_index(fam):
    if id(fam) in _SENT:
        return _SENT[id(fam)]
    try:
        from itertools import islice
        from ovos_spec_tools.expansion import iter_expand
    except Exception:
        _SENT[id(fam)] = ({}, {})
        return _SENT[id(fam)]
    per, owners = {}, defaultdict(set)
    for name, r in fam.repos.items():
        if name.endswith("-example"):
            continue
        for intent, lines in ((r["locale"].get("templates") or {}).items()):
            got = []
            for line in lines:
                try:
                    for s in islice(iter_expand(line), PER_TEMPLATE):
                        got.append(s)
                except Exception:
                    continue
                if len(got) >= PER_INTENT:
                    break
            seen = list(dict.fromkeys(got))
            if not seen:
                continue
            per.setdefault(name, {})[intent] = seen
            for s in seen:
                words = [w for w in s.split() if not w.startswith("{")]
                if len(words) < 2:      # "{query}" or "play {x}" says too little to count as a clash
                    continue
                owners[re.sub(r"\{[^}]*\}", "{}", s.lower())].add((name, intent))
    _SENT[id(fam)] = (per, owners)
    return _SENT[id(fam)]


def collisions(fam, name):
    """{intent: {(other repo, other intent): [sentence, …]}} – the same sentence in another skill."""
    per, owners = sentence_index(fam)
    out = {}
    for intent, sents in (per.get(name) or {}).items():
        for s in sents:
            key = re.sub(r"\{[^}]*\}", "{}", s.lower())
            for other in owners.get(key, ()):
                if other[0] != name:
                    out.setdefault(intent, {}).setdefault(other, []).append(s)
    return out


def sentences_section(fam, r):
    """The skill's sentences per intent, unfolded, and where another skill has the very same sentence."""
    per, _ = sentence_index(fam)
    mine = per.get(r["name"])
    if not mine:
        return []
    clash = collisions(fam, r["name"])
    n = sum(len(v) for v in clash.values())
    b = ['<h2 id="sentences">What you can say to it</h2>',
         "<p>Its English (en-US) intent templates unfolded into the sentences they match (ovos-spec-tools' "
         f"<code>expand</code>, at most {PER_INTENT} an intent)."
         + (f' <span class="warn">{len(clash)} of its intents share sentences with other skills</span> – which one '
            "answers then depends on the pipeline and on how sure each matcher is."
            if clash else ' <span class="ok">No other skill in the atlas has the same sentences.</span>') + "</p>"]
    for intent in sorted(mine):
        sents = mine[intent]
        sample = sents[:40]
        others = clash.get(intent) or {}
        head = (f'<code>{esc(intent)}</code> <span class="meta">{len(sents)} sentences</span>'
                + (f' <span class="warn">· shared with {len(others)}</span>' if others else ""))
        body = "<ul class=\"says\">" + "".join(f"<li>{esc(s)}</li>" for s in sample) + "</ul>"
        if len(sents) > len(sample):
            body += f'<p class="meta">… and {len(sents) - len(sample)} more.</p>'
        if others:
            body += "<p><b>The same sentence in another skill:</b></p><ul>" + "".join(
                f'<li><a href="c-{esc(o)}.html#sentences">{esc(o)}</a> <code>{esc(oi)}</code>: '
                + ", ".join(f"“{esc(s)}”" for s in ss[:3]) + (f' <span class="meta">+{len(ss) - 3}</span>' if len(ss) > 3 else "")
                + "</li>" for (o, oi), ss in sorted(others.items()))
            body += "</ul>"
        b.append(f"<details{' class=clash' if others else ''}><summary>{head}</summary>{body}</details>")
    return b


def settings_preview(r):
    """The settings as a user meets them: a still picture of the control-panel page, nothing saved."""
    fields = []
    for s in r["settings"]:
        label = esc(s.get("label") or s["name"])
        d = s.get("default")
        kind = (s.get("type") or "").lower()
        if s.get("options"):
            inp = "<select disabled>" + "".join(
                f'<option{" selected" if o == d else ""}>{esc(o)}</option>' for o in s["options"]) + "</select>"
        elif kind in ("bool", "boolean", "checkbox", "toggle", "switch"):
            inp = f'<span class="toggle{" on" if d else ""}"></span>'
        elif kind in ("number", "int", "integer", "float", "slider", "range"):
            inp = f'<input type="number" disabled value="{esc(d if d is not None else "")}">'
        elif kind == "password":
            inp = '<input type="password" disabled value="••••">'
        else:
            inp = f'<input type="text" disabled value="{esc(d if d is not None else "")}">'
        hint = f'<small>{esc(s["hint"])}</small>' if s.get("hint") else ""
        fields.append(f"<label><span>{label}{hint}</span>{inp}</label>")
    if not fields:
        return []
    return [f'<div class="preview" aria-label="How its settings page looks"><div class="ph">{esc(r["name"])} · settings'
            '<span>preview</span></div>' + "".join(fields) + "</div>"]


def dep_tree(fam, name, graph, depth=5):
    """What it is built on, step by step, folded: a <details> per repo that is itself built on something."""
    def walk(n, level, path):
        kids = graph.get(n, [])
        if not kids:
            return f'<li><a href="c-{esc(n)}.html">{esc(n)}</a></li>'
        if n in path or level >= depth:
            return f'<li><a href="c-{esc(n)}.html">{esc(n)}</a> <span class="meta">…</span></li>'
        inner = "".join(walk(k, level + 1, path | {n}) for k in kids)
        return (f'<li><details><summary><a href="c-{esc(n)}.html">{esc(n)}</a> '
                f'<span class="meta">{len(kids)}</span></summary><ul>{inner}</ul></details></li>')
    kids = graph.get(name, [])
    if not kids:
        return ""
    return '<ul class="tree">' + "".join(walk(k, 1, {name}) for k in kids) + "</ul>"


def report_card(fam, r, issues, chk):
    """The repo at a glance, at the top of its page: each tile links to the section that says more."""
    warn = sum(1 for h in issues if h["level"] == "warn")
    note = sum(1 for h in issues if h["level"] == "note")
    lint = (r.get("locale") or {}).get("lint") or {}
    errs, wns = len(lint.get("errors") or []), len(lint.get("warnings") or [])
    pairs = fam.name_pairs(r)
    legacy = len(names_todo(pairs))
    described = bool(r.get("busdoc_from") or (r.get("busdoc") and not r["busdoc"].get("error")))
    langs = len(r["locale"]["languages"])
    clash = collisions(fam, r["name"])
    said = set(r["emits"]) | set(r["listens"])

    def tile(cls, big, small, href=None):
        if not href:
            return f'<span class="tile {cls}"><b>{big}</b><span>{small}</span></span>'
        return f'<a class="tile {cls}" href="{href}"><b>{big}</b><span>{small}</span></a>'

    tiles = [tile("warn" if warn else ("note" if note else "ok"), "✓" if not (warn or note) else f"{warn}·{note}",
                  "Health" if not (warn or note) else "Health: warn · note", "#health" if issues else None)]
    if lint:
        tiles.append(tile("warn" if errs else ("note" if wns else "ok"), "✓" if not (errs or wns) else f"{errs}·{wns}",
                          "ovos-spec-lint" if not (errs or wns) else "lint: errors · warnings", "#health"))
    if said:
        tiles.append(tile("ok" if not legacy else "note", "✓" if not legacy else str(legacy),
                          "ovos.* names ready" if not legacy else "ovos.* names to look at",
                          "#migration" if pairs else "#sends"))
        tiles.append(tile("ok" if described else "warn", "✓" if described else "✗", "bus.yaml" if described else "not described",
                          "#sends"))
    if r["locale"]["intent_files"]:
        tiles.append(tile("ok" if not clash else "note", "✓" if not clash else str(len(clash)),
                          "own sentences" if not clash else "intents shared", "#sentences"))
    if langs:
        tiles.append(tile("ok" if langs > 1 else "note", str(langs), "languages" if langs > 1 else "language"))
    st, text = pypi_state(r)
    if st:
        tiles.append(tile({"ok": "ok", "unreleased": "note", "behind": "note", "missing": "warn"}.get(st, "none"),
                          {"ok": "✓", "unreleased": "↑", "behind": "≠", "missing": "✗", "unknown": "?"}[st],
                          {"ok": "on PyPI", "unreleased": "not released yet", "behind": "PyPI is ahead",
                           "missing": "not on PyPI", "unknown": "PyPI unknown"}[st], "#channels"))
    for c, x in chk.items():
        bad = x["in"] and x["where"] == "older"
        held = x["in"] and x["clash"] and x["where"] == "inside"
        mark = "–" if not x["in"] else ("✗" if bad else ("↑" if x["where"] == "newer" or held else "✓"))
        cls = "warn" if bad else ("note" if mark == "↑" else ("ok" if x["in"] else "none"))
        tiles.append(tile(cls, mark, c, "#channels"))
    if r.get("date"):
        tiles.append(tile("none", esc(str(r["date"])[:10]), "last commit"))
    return ['<div class="card">' + "".join(tiles) + "</div>"]


# ----------------------------------------------------------------------------- the whole ecosystem

def spark(values, w=220, h=44):
    """A small line of numbers over the nights, as SVG."""
    vals = [v for v in values if isinstance(v, (int, float))]
    if len(vals) < 2:
        return '<span class="meta">one night so far</span>'
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * (w - 4) / (len(vals) - 1) + 2:.1f},{h - 4 - (v - lo) * (h - 8) / span:.1f}" for i, v in enumerate(vals))
    return (f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="from {vals[0]} to {vals[-1]}">'
            f'<polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="2"/></svg>')


def eco_collisions(fam):
    """Pairs of intents in different skills that share sentences: [((repo, intent), (repo, intent), [sentences])]."""
    _, owners = sentence_index(fam)
    pairs = defaultdict(list)
    for s, who in owners.items():
        who = sorted(who)
        for i, a in enumerate(who):
            for b in who[i + 1:]:
                if a[0] != b[0]:
                    pairs[(a, b)].append(s)
    return sorted(pairs.items(), key=lambda x: (-len(x[1]), x[0]))


def eco_channels(fam):
    """For each channel: what it installs, and where the installed version's requirements don't fit."""
    out = {}
    for c in fam.channels:
        installed, odd, held, waiting = 0, [], [], 0
        for name, r in fam.repos.items():
            x = channel_check(fam, r).get(c)
            if not x or not x["in"]:
                continue
            installed += 1
            if x["where"] == "older":
                odd.append((name, x))
            elif x["clash"] and x["where"] == "inside":
                held.append((name, x))
            elif x["where"] == "newer":
                waiting += 1
        out[c] = (installed, odd, held, waiting)
    return out


def eco_specs(fam):
    """Per OVOS specification: its topics, the repos using the ovos.* names and those still on the old ones."""
    specs = defaultdict(lambda: {"topics": set(), "new": set(), "old": set()})
    whole = lambda s: (s or "–").split(" §")[0].strip()
    for topic, info in fam.spec_topics.items():
        specs[whole(info.get("spec"))]["topics"].add(topic)
    for name, r in fam.repos.items():
        for p in fam.name_pairs(r):
            specs[whole((fam.spec_of(p["old"]) or {}).get("spec"))]["new" if p["verdict"] == "ok" else "old"].add(name)
    for v in specs.values():
        v["new"] -= v["old"]       # ready: every pair of that spec it uses is
    return dict(sorted(specs.items()))


def eco_data(fam):
    """Messages whose data keys in the code and in their description don't agree."""
    out = []
    for m in sorted(fam.msgs):
        keys, documented = fam.data(m)
        if not keys or not documented:
            continue
        sent_only = sorted(set(keys) - set(documented))
        doc_only = sorted(set(documented) - set(keys))
        if sent_only or doc_only:
            out.append((m, sent_only, doc_only))
    return out


def eco_languages(fam):
    """For each language: repos that speak it, and how many of the skills' intents it covers."""
    repos, intents = defaultdict(int), defaultdict(int)
    total = 0
    for r in fam.repos.values():
        for l in r["locale"]["languages"]:
            repos[l] += 1
        for intent, langs in (r["locale"]["intent_files"] or {}).items():
            total += 1
            for l in langs:
                intents[l] += 1
    return sorted(repos.items(), key=lambda x: (-x[1], x[0])), intents, total


def ecosystem_page(fam):
    b = ["<h1>The ecosystem</h1>",
         f"<p>{S['the_family'][0].upper() + S['the_family'][1:]} as a whole: where skills share sentences, what each OVOS "
         "channel installs and where it doesn't fit, how far the move to OpenVoiceOS' specifications has come, "
         "message data that doesn't match its description, the languages, and the numbers night by night.</p>",
         '<ul class="toc"><li><a href="#collisions">Shared sentences</a></li><li><a href="#channels">Channels</a></li>'
         '<li><a href="#specs">Specifications</a></li><li><a href="#data">Message data</a></li>'
         '<li><a href="#languages">Languages</a></li><li><a href="#timelines">Night by night</a></li></ul>']

    pairs = eco_collisions(fam)
    b.append(f'<h2 id="collisions">Shared sentences ({len(pairs)})</h2>'
             "<p>Two intents in different skills that match the very same English sentence (slots count as alike; "
             "sentences with fewer than two real words are left out). Which one answers then depends on the "
             "pipeline's order and on how sure each matcher is – worth a look by both skills' authors.</p>")
    if pairs:
        rows = "".join(
            f'<tr><td><a href="c-{esc(a[0])}.html#sentences">{esc(a[0])}</a> <code>{esc(a[1])}</code></td>'
            f'<td><a href="c-{esc(c[0])}.html#sentences">{esc(c[0])}</a> <code>{esc(c[1])}</code></td>'
            f'<td>{len(ss)}</td><td>“{esc(ss[0])}”' + (f" <span class=meta>+{len(ss) - 1}</span>" if len(ss) > 1 else "") + "</td></tr>"
            for (a, c), ss in pairs[:150])
        b.append(f"<table><tr><th>Skill and intent</th><th>Shares with</th><th>Sentences</th><th>For example</th></tr>{rows}</table>"
                 + (f'<p class="meta">The 150 with most sentences in common, of {len(pairs)}.</p>' if len(pairs) > 150 else ""))

    if fam.channels:
        b.append('<h2 id="channels">What each channel installs</h2>'
                 "<p>From OpenVoiceOS' constraints files, read from the version numbers – nothing is installed. "
                 "<b>Held back</b>: the channel's range lets today's version in, but what it asks for doesn't fit the "
                 "versions the same channel pins, so an install gets an older release from the range. "
                 "<b>Ahead</b>: today's code is past the channel's range, as it should be between releases. "
                 "<b>Odd</b>: the channel asks for a newer version than the code has.</p>")
        eco = eco_channels(fam)
        rows = []
        for c, (n, odd, held, waiting) in eco.items():
            rows.append(f'<tr><th><a href="{esc(fam.channels[c]["url"])}">{esc(c)}</a></th><td>{n} repos</td>'
                        f'<td>{"<span class=note>" + str(len(held)) + "</span>" if held else "<span class=ok>0</span>"}</td>'
                        f'<td>{waiting}</td>'
                        f'<td>{"<span class=warn>" + str(len(odd)) + "</span>" if odd else "<span class=ok>0</span>"}</td></tr>')
        b.append("<table><tr><th>Channel</th><th>Installs</th><th>Held back</th><th>Ahead</th><th>Odd</th></tr>" + "".join(rows) + "</table>")
        for c, (n, odd, held, waiting) in eco.items():
            for label, items in (("held back", held), ("odd", odd)):
                if items:
                    b.append(f"<details><summary>{esc(c)}: {len(items)} {label}</summary><ul>" + "".join(
                        f'<li><a href="c-{esc(name)}.html#channels">{esc(name)}</a> <code>{esc(x["range"])}</code>: '
                        + ("; ".join(f"needs <code>{esc(pkg)}{esc(want)}</code>, pins <code>{esc(pin)}</code>" for pkg, want, pin in x["clash"])
                           or "today's version is older than the channel asks for") + "</li>" for name, x in items) + "</ul></details>")

    specs = eco_specs(fam)
    if specs:
        rows = "".join(
            f'<tr><td>{esc(sp)}</td><td>{len(v["topics"])}</td><td>{len(v["new"])}</td>'
            f'<td>{"<span class=note>" + str(len(v["old"])) + "</span>" if v["old"] else "<span class=ok>0</span>"}</td>'
            f'<td>{bar(len(v["new"]), len(v["new"] | v["old"]))}</td></tr>' for sp, v in specs.items())
        b.append('<h2 id="specs">OpenVoiceOS\' specifications</h2>'
                 "<p>Each specification ovos-spec-tools knows, its bus topics, the repos whose use of its renamed "
                 "messages is ready, and those with something to look at. " + bridge_line(fam) +
                 ("Ready means hearing and sending the <code>ovos.*</code> name." if fam.bridged.get("stable") else
                  "Until stable has the bridge, ready means hearing both names and sending the old one: that works "
                  "on every channel, and the bridge sends the <code>ovos.*</code> name where it is.") + "</p>"
                 f"<table><tr><th>Spec</th><th>Topics</th><th>Repos ready</th><th>… to look at</th><th>Ready</th></tr>{rows}</table>")
        todo = {}
        for name, r in fam.repos.items():
            t = names_todo(fam.name_pairs(r))
            if t:
                todo[name] = t
        if todo:
            how = {("listens", "old"): "hear the ovos.* name too", ("listens", "new"): "hear the old name too",
                   ("emits", "new"): "send the old name", ("emits", "both"): "send only the old name",
                   ("emits", "old"): "send the ovos.* name"}
            later = {**how, ("emits", "both"): "send only the ovos.* name"}
            ways = lambda n: later if fam.bridged.get("stable") or fam.brings_bridge(fam.repos[n]) else how
            b.append(f"<details><summary>The {len(todo)} repos with names to look at</summary><ul>" + "".join(
                f'<li><a href="c-{esc(n)}.html#migration">{esc(n)}</a>: ' + ", ".join(
                    f'<code>{esc(p["old"] if p["state"] == "old" else p["new"])}</code> ({ways(n).get((p["side"], p["state"]), "")})'
                    for p in ps) + "</li>"
                for n, ps in sorted(todo.items(), key=lambda x: (-len(x[1]), x[0]))) + "</ul></details>")

    data = eco_data(fam)
    b.append(f'<h2 id="data">Message data ({len(data)})</h2>'
             "<p>Messages whose data keys in the code (what is put into <code>data</code> when it is sent) and in "
             "their description (a <code>docs/bus.yaml</code> or OpenVoiceOS' message spec) don't agree. A key only "
             "in the code is undocumented; a key only in the description may be gone – or set where the atlas "
             "can't see it.</p>")
    if data:
        rows = "".join(
            f'<tr><td>{msg_link(fam, m)}</td><td>{", ".join("<code>" + esc(k) + "</code>" for k in a) or ""}</td>'
            f'<td>{", ".join("<code>" + esc(k) + "</code>" for k in d) or ""}</td></tr>' for m, a, d in data[:200])
        b.append(f"<table><tr><th>Message</th><th>Sent, not described</th><th>Described, not seen sent</th></tr>{rows}</table>")

    langs, intents, total = eco_languages(fam)
    if langs:
        rows = "".join(
            f'<tr><td><code>{esc(l)}</code></td><td>{n}</td><td>{intents.get(l, 0)}</td><td>{bar(intents.get(l, 0), total)}</td></tr>'
            for l, n in langs)
        b.append('<h2 id="languages">Languages</h2>'
                 f"<p>Each language the repos' <code>locale/</code> folders have, the repos that have it, and how many "
                 f"of the {total} skill intents can be said in it.</p>"
                 '<p><input type="search" class="filter" id="langfilter" placeholder="Filter: da, de-DE …" aria-label="Filter languages"></p>'
                 f'<table id="langs"><tr><th>Language</th><th>Repos</th><th>Intents</th><th>Of all intents</th></tr>{rows}</table>'
                 """<script>(function(){var f=document.getElementById("langfilter");f.addEventListener("input",function(){
var q=f.value.trim().toLowerCase();document.querySelectorAll("#langs tr").forEach(function(tr,i){if(i)tr.hidden=q&&tr.cells[0].textContent.toLowerCase().indexOf(q)<0;});});})();</script>""")

    lines = HIST.get("stats") or []
    b.append('<h2 id="timelines">Night by night</h2>')
    if lines:
        what = [("repos", "Repos"), ("messages", "Bus messages"), ("warn", "Health findings to fix"),
                ("lint_errors", "ovos-spec-lint errors"), ("legacy", "Old names still used"),
                ("languages", "Languages")]
        rows = "".join(
            f'<tr><th>{label}</th><td>{lines[-1].get(k, "")}</td><td>{spark([l.get(k) for l in lines])}</td></tr>'
            for k, label in what if any(k in l for l in lines))
        b.append(f'<p>Since {esc(lines[0]["date"])}, from <a href="data/stats.json">data/stats.json</a>; what changed is on '
                 f'<a href="changes.html">Changes</a>.</p><table><tr><th></th><th>Tonight</th><th>Over the nights</th></tr>{rows}</table>')
    else:
        b.append('<p class="meta">The numbers are kept from the first night the history is on.</p>')
    return "\n".join(b)


def bar(n, total):
    pct = round(100 * n / total) if total else 0
    return f'<span class="bar"><span style="width:{pct}%"></span></span> <span class="meta">{pct}%</span>'


# ----------------------------------------------------------------------------- for other tools: api/ and badges

API_VERSION = 1


def api_repo(fam, r):
    """Everything the atlas knows about one repo, for api/repos/<name>.json."""
    name, p = r["name"], r["pyproject"] or {}
    issues = [h for h in health(fam) if h["repo"] == name]
    lint = (r.get("locale") or {}).get("lint") or {}
    chk = channel_check(fam, r)
    shared = []
    for intent, others in collisions(fam, name).items():
        for (o, oi), ss in sorted(others.items()):
            shared.append({"intent": intent, "repo": o, "other_intent": oi, "sentences": len(ss), "example": ss[0]})
    st, text = pypi_state(r)
    return {
        "api": API_VERSION, "made": fam.made, "name": name, "full": r["full"], "page": f'{S["url"]}c-{name}.html',
        "kind": p.get("kind") or "app / tool", "summary": p.get("summary") or r.get("about") or "",
        "package": p.get("package"), "version": p.get("version"), "commit": r.get("commit"), "date": r.get("date"),
        "license": p.get("license"), "python": p.get("python"),
        "pypi": dict(r.get("pypi") or {}, state=st, says=text) if st else None,
        "channels": {c: {"installs": x["range"], "today": x["where"],
                         "held_back": bool(x["in"] and x["clash"] and x["where"] == "inside"),
                         "needs": [{"package": a, "wants": w, "channel_pins": pin} for a, w, pin in x["clash"]]}
                     for c, x in chk.items() if x["in"] or x["clash"]},
        "health": {"to_fix": sum(1 for h in issues if h["level"] == "warn"),
                   "to_look_at": sum(1 for h in issues if h["level"] == "note"),
                   "findings": [{"what": h["what"], "level": h["level"], "count": h.get("count") or 1,
                                 "items": (h.get("items") or [])[:50]} for h in issues]},
        "lint": {"errors": len(lint.get("errors") or []), "warnings": len(lint.get("warnings") or [])} if lint else None,
        "sends": sorted(r["emits"]), "hears": sorted(r["listens"]),
        "old_names": [{"old": m, "new": fam.modern[m], "spec": (fam.spec_of(m) or {}).get("spec")}
                      for m in sorted(set(r["emits"]) | set(r["listens"])) if m in fam.modern],
        "names": [dict(p, side="sends" if p["side"] == "emits" else "hears") for p in fam.name_pairs(r)],
        "built_on": fam.deps(r), "used_by": fam.used_by(name),
        "languages": r["locale"]["languages"],
        "intents": {k: {"languages": v, "sentences_en": (r["locale"].get("samples") or {}).get(k)}
                    for k, v in (r["locale"]["intent_files"] or {}).items()},
        "shared_sentences": shared,
        "settings": [{k: s.get(k) for k in ("name", "label", "type", "default", "options", "where")} for s in r["settings"]],
        "changes": [{"date": d, **c} for d, c in (HIST["by_repo"].get(r["full"].lower()) or [])[:30]],
    }


def badge(label, message, color):
    """A shields.io endpoint: https://img.shields.io/endpoint?url=<this file's address>"""
    return {"schemaVersion": 1, "label": label, "message": message, "color": color, "namedLogo": "", "cacheSeconds": 3600}


def write_api(fam):
    """api/: the atlas as JSON for tools, MCP servers and skills – one file a repo, the messages, the channels,
    the changes – and shields.io badges. Static files, remade every night; nothing to ask, nothing to run."""
    api = SITE / "api"
    for sub in ("repos", "badge"):
        (api / sub).mkdir(parents=True, exist_ok=True)
    dump = lambda path, data: path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    index = {}
    for name, r in sorted(fam.repos.items()):
        x = api_repo(fam, r)
        dump(api / "repos" / f"{name}.json", x)
        index[name] = {"full": x["full"], "kind": x["kind"], "version": x["version"], "package": x["package"],
                       "summary": x["summary"][:160], "to_fix": x["health"]["to_fix"],
                       "pypi": (x["pypi"] or {}).get("state"), "channels": sorted(x["channels"]),
                       "languages": len(x["languages"]), "old_names": len(x["old_names"]),
                       "names_to_look_at": sum(1 for p in x["names"] if p["verdict"] != "ok"), "built_on": x["built_on"]}
        # badges: its health in the atlas, and the OVOS channels that install it
        warn = x["health"]["to_fix"]
        dump(api / "badge" / f"{name}-health.json",
             badge("OVOS Atlas", "healthy" if not warn else f"{warn} to fix", "brightgreen" if not warn else "orange"))
        chans = [c for c, v in x["channels"].items() if v["installs"]]
        dump(api / "badge" / f"{name}-channels.json",
             badge("OVOS", " · ".join(chans) if chans else "in no channel", "blue" if chans else "lightgrey"))
        if x["pypi"]:
            pp = x["pypi"]
            dump(api / "badge" / f"{name}-pypi.json",
                 badge("PyPI", {"ok": pp.get("latest") or "released", "unreleased": "unreleased code",
                                "behind": "code behind PyPI", "missing": "not on PyPI", "unknown": "unknown"}[pp["state"]],
                       {"ok": "brightgreen", "unreleased": "yellow", "behind": "yellow", "missing": "red"}.get(pp["state"], "lightgrey")))
    dump(api / "repos.json", {"api": API_VERSION, "made": fam.made, "repos": index})
    msgs = {}
    for m in sorted(fam.msgs):
        info = fam.spec_of(m) or {}
        msgs[m] = {"senders": fam.senders(m), "listeners": fam.listeners(m),
                   "about": fam.description(m) or "", "also_as": fam.counterpart(m),
                   "spec": info.get("spec"), "ovos": fam.is_ovos(m),
                   "page": f'{S["url"]}bus-{slug(namespace(m))}.html#{slug(m)}'}
    dump(api / "messages.json", {"api": API_VERSION, "made": fam.made, "messages": msgs})
    dump(api / "channels.json", {"api": API_VERSION, "made": fam.made, "channels": {
        c: {"constraints": info["url"], "pipeline": info.get("pipeline") or [], "pins": info["pins"]} for c, info in fam.channels.items()}})
    dump(api / "changes.json", {"api": API_VERSION, "made": fam.made, "nights": HIST["nights"]})
    dump(api / "index.json", {"api": API_VERSION, "made": fam.made, "site": S["url"], "files": {
        "repos": "api/repos.json", "repo": "api/repos/<name>.json", "messages": "api/messages.json",
        "channels": "api/channels.json", "changes": "api/changes.json",
        "badge": "api/badge/<name>-{health,channels,pypi}.json (shields.io endpoint)",
        "simulation": "sim.json, sim-<language>.json", "map": "universe.json"}})


def badges_section(r):
    """Copy-ready badges for a repo's README."""
    name, base = r["name"], S["url"]
    kinds = ["health", "channels"] + (["pypi"] if r.get("pypi") else [])
    md = "\n".join(f'[![{k}](https://img.shields.io/endpoint?url={base}api/badge/{name}-{k}.json)]({base}c-{name}.html)' for k in kinds)
    return [f'<details class="fold"><summary>Badges for its README, and its data as JSON</summary>'
            f'<p>Shields.io badges, remade every night:</p><pre><code>{esc(md)}</code></pre>'
            f'<p>Everything on this page as JSON: <a href="api/repos/{esc(name)}.json"><code>api/repos/{esc(name)}.json</code></a> '
            '– see <a href="api/index.json">api/index.json</a> for the rest.</p></details>']


# ----------------------------------------------------------------------------- night by night

#: what tools/history.py found: {"nights": [...], "by_repo": {owner/repo: [(date, change), …]}, "since"}
HIST = {"nights": [], "by_repo": {}, "since": None}


def snapshot(fam):
    """Tonight's slim picture of every repo, for tomorrow's build to compare with (data/snapshot.json)."""
    counts = defaultdict(lambda: {"warn": 0, "note": 0})
    for h in health(fam):
        if h["level"] in ("warn", "note"):
            counts[h["repo"]][h["level"]] += h.get("count") or 1
    out = {}
    for name, r in fam.repos.items():
        p = r["pyproject"] or {}
        lint = (r.get("locale") or {}).get("lint") or {}
        said = set(r["emits"]) | set(r["listens"])
        out[r["full"].lower()] = {
            "name": name, "full": r["full"], "kind": p.get("kind") or "app / tool", "version": p.get("version") or "",
            "commit": (r.get("commit") or "")[:12], "emits": sorted(r["emits"]), "listens": sorted(r["listens"]),
            "legacy": sorted(m for m in said if m in fam.modern),
            "warn": counts[name]["warn"], "note": counts[name]["note"],
            "lint": [len(lint.get("errors") or []), len(lint.get("warnings") or [])],
            "deps": fam.deps(r), "channels": fam.channels_of(r) if fam.channels else {},
            "languages": len(r["locale"]["languages"]),
            "pypi": [(r.get("pypi") or {}).get("stable"), (r.get("pypi") or {}).get("latest")] if (r.get("pypi") or {}).get("on") else None,
        }
    return out


def change_html(fam, c):
    """One change, its message names linked to their pages and repo names to theirs."""
    def item(x):
        if c["kind"] == "deps" and x in fam.repos:
            return f'<a href="c-{esc(x)}.html">{esc(x)}</a>'
        if x in fam.msgs:
            return f'<a href="bus-{slug(namespace(x))}.html#{slug(x)}"><code>{esc(x)}</code></a>'
        return f"<code>{esc(x)}</code>"
    items = c.get("items") or []
    shown = ", ".join(item(x) for x in items[:8]) + (f' <span class="meta">+{len(items) - 8}</span>' if len(items) > 8 else "")
    return esc(c["what"]) + (" " + shown if items else "")


WATCH_JS = """<script>
(function () {
  var KEY = "%(store)s-watch", SEEN = "%(store)s-seen";
  function get() { try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) { return []; } }
  function put(l) { try { localStorage.setItem(KEY, JSON.stringify(l)); } catch (e) {} }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  document.querySelectorAll("button.watch").forEach(function (b) {
    function show() { var on = get().indexOf(b.dataset.w) >= 0; b.textContent = on ? "★ Watching" : "☆ Watch";
                      b.setAttribute("aria-pressed", on ? "true" : "false");
                      b.title = on ? "Stop watching it (kept in this browser only)" : "Watch it: its changes show on the front page (kept in this browser only)"; }
    b.addEventListener("click", function () { var l = get(), i = l.indexOf(b.dataset.w); if (i >= 0) l.splice(i, 1); else l.push(b.dataset.w); put(l); show(); });
    show();
  });
  // the changes page: only the repos you watch
  var only = document.getElementById("only-watched");
  if (only) only.addEventListener("change", function () {
    var l = get();
    document.querySelectorAll("li[data-r]").forEach(function (li) { li.hidden = only.checked && l.indexOf(li.dataset.r) < 0; });
  });
  // the front page: your repos, changed since your last visit
  var box = document.getElementById("watched"), list = get();
  if (!box || !list.length) return;
  fetch("data/changes.json").then(function (r) { return r.json(); }).then(function (nights) {
    var seen = ""; try { seen = localStorage.getItem(SEEN) || ""; } catch (e) {}
    var per = {};
    list.forEach(function (n) { per[n] = []; });
    nights.forEach(function (night) {
      if (seen && night.date <= seen) return;
      night.changes.forEach(function (c) { if (per[c.name]) per[c.name].push([night.date, c]); });
    });
    var rows = list.slice().sort().map(function (n) {
      var cs = per[n];
      return '<li><a data-c="' + esc(n) + '">' + esc(n) + "</a>" + (cs.length ?
        ": " + cs.slice(0, 6).map(function (x) { return esc(x[1].what) + (x[1].items ? " " + esc(x[1].items.slice(0, 3).join(", ")) + (x[1].items.length > 3 ? " …" : "") : ""); }).join("; ") +
        (cs.length > 6 ? ' <span class="meta">+' + (cs.length - 6) + "</span>" : "") : ' <span class="meta">– nothing new</span>') + "</li>";
    });
    var changed = list.filter(function (n) { return per[n].length; }).length;
    box.innerHTML = "<h3>☆ Your repos" + (seen ? " – since your last visit, " + esc(seen) : "") + "</h3>" +
      '<p class="meta">' + changed + " of " + list.length + " changed. Kept in this browser only; " +
      '<a href="changes.html">every change</a>.</p><ul>' + rows.join("") + '</ul><button type="button" class="seen">Mark as seen</button>';
    box.querySelectorAll("a[data-c]").forEach(function (a) { a.href = "c-" + encodeURIComponent(a.dataset.c) + ".html"; });
    box.hidden = false;
    box.querySelector(".seen").addEventListener("click", function () {
      try { localStorage.setItem(SEEN, nights.length ? nights[0].date : ""); } catch (e) {}
      box.querySelector(".seen").textContent = "Seen ✓";
    });
  }).catch(function () {});
})();
</script>"""


def recent_changes(fam, r):
    """A component's own changes, night by night, with its feed and the ☆."""
    if not S["history"]:
        return []
    items = HIST["by_repo"].get(r["full"].lower()) or []
    feed = f"feeds/{slug(r['name'])}.xml"
    b = ['<h2 id="changes">Recent changes</h2>',
         f'<p>Night by night, as the atlas read it{(" since " + esc(HIST["since"])) if HIST["since"] else ""}. '
         f'<a href="{feed}">Its feed</a> · <a href="changes.html">every repo\'s</a>.</p>']
    if items:
        b.append("<ul>" + "".join(f'<li><span class="meta">{esc(d)}</span> {change_html(fam, c)}</li>' for d, c in items[:40]) + "</ul>")
    else:
        b.append('<p class="meta">Nothing has changed since then.</p>')
    return b


def changes_page(fam):
    feeds = ('<a href="feeds/all.xml">everything</a>, one for each owner (as '
             + ", ".join(f'<a href="feeds/owner-{slug(o)}.xml">{esc(o)}</a>'
                         for o in sorted({r["full"].split("/")[0] for r in fam.repos.values()}, key=str.lower)[:3])
             + ' …) and one for each repo, linked from its page')
    b = ["<h1>Changes</h1>",
         f"<p>What changed in {S['the_family']}, night by night: new and gone repos, versions, the bus messages they send "
         "and hear, Health, ovos-spec-lint, legacy names, dependencies, OpenVoiceOS' channels and languages. "
         f"Kept for the last nights; as feeds too: {feeds}.</p>",
         '<p><label><input type="checkbox" id="only-watched"> only the repos I watch (☆ on a repo\'s page, kept in this browser)</label></p>']
    # a repo that is gone, or has another name now, has no page to link to
    here = lambda n: f'<a href="c-{esc(n)}.html">{esc(n)}</a>' if n in fam.repos else esc(n)
    for night in HIST["nights"]:
        cs = night["changes"]
        b.append(f'<h2 id="{esc(night["date"])}">{esc(night["date"])}</h2>')
        if night.get("first") and not cs:
            b.append(f'<p class="meta">The night the atlas began keeping its history.</p>')
            continue
        if not cs:
            b.append('<p class="meta">Nothing changed.</p>')
            continue
        per = defaultdict(list)
        for c in cs:
            per[c["name"]].append(c)
        b.append(f'<p class="meta">{len(cs)} changes in {len(per)} repos.</p><ul>' + "".join(
            f'<li data-r="{esc(n)}">{here(n)}: ' + "; ".join(change_html(fam, c) for c in per[n]) + "</li>"
            for n in sorted(per, key=str.lower)) + "</ul>")
    b.append(WATCH_JS % {"store": S["storage"]})
    return "\n".join(b)


def write_history(fam, n):
    """Tonight's snapshot, changes and numbers, and the feeds, into site/data and site/feeds."""
    import history
    base = S["url"]
    snap = snapshot(fam)
    prev = history.fetch(base, "snapshot.json")
    date = fam.made[:10]
    changes = history.diff(prev, snap) if prev else []
    nights = history.merge(history.fetch(base, "changes.json"), date, fam.made, changes)
    numbers = {k: v for k, v in n.items() if isinstance(v, int)}
    numbers["legacy"] = sum(len(s["legacy"]) for s in snap.values())
    numbers["warn"] = sum(s["warn"] for s in snap.values())
    numbers["lint_errors"] = sum(s["lint"][0] for s in snap.values())
    lines = history.stats(history.fetch(base, "stats.json"), date, numbers)
    HIST["stats"] = lines
    (SITE / "data").mkdir(exist_ok=True)
    for name, data in (("snapshot.json", snap), ("changes.json", nights), ("stats.json", lines)):
        (SITE / "data" / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    HIST["nights"] = nights
    HIST["since"] = nights[-1]["date"] if nights else None
    by_repo = defaultdict(list)
    for night in nights:
        for c in night["changes"]:
            by_repo[c["repo"]].append((night["date"], c))
    HIST["by_repo"] = by_repo

    # the feeds: everything, per owner, per repo
    feeds = SITE / "feeds"
    feeds.mkdir(exist_ok=True)
    url = S["url"]

    def entries(select, key, link):
        out = []
        for night in nights:
            cs = [c for c in night["changes"] if select(c)]
            if not cs:
                continue
            html_ = "<ul>" + "".join(f"<li><b>{esc(c['name'])}</b>: {change_html(fam, c)}</li>" for c in cs) + "</ul>"
            html_ = re.sub(r'href="(?!https?:)', f'href="{url}', html_)
            title = (f"{night['date']}: " + (f"{len(cs)} changes" if len(cs) > 1 else cs[0]["what"]))
            out.append({"id": f"tag:emkay.ai,2026:{S['repo']}/{key}/{night['date']}", "title": title,
                        "updated": night["date"], "link": link(night), "html": html_})
        return out

    (feeds / "all.xml").write_text(history.atom(
        f"tag:emkay.ai,2026:{S['repo']}/all", f"{S['title']}: every change", f"{url}feeds/all.xml", f"{url}changes.html",
        entries(lambda c: True, "all", lambda night: f"{url}changes.html#{night['date']}")), encoding="utf-8")
    for owner in {r["full"].split("/")[0] for r in fam.repos.values()}:
        o = owner.lower()
        (feeds / f"owner-{slug(owner)}.xml").write_text(history.atom(
            f"tag:emkay.ai,2026:{S['repo']}/owner/{o}", f"{S['title']}: {owner}", f"{url}feeds/owner-{slug(owner)}.xml",
            f"{url}changes.html", entries(lambda c, o=o: c["repo"].split("/")[0] == o, f"owner/{o}",
                                          lambda night: f"{url}changes.html#{night['date']}")), encoding="utf-8")
    for name, r in fam.repos.items():
        full = r["full"].lower()
        (feeds / f"{slug(name)}.xml").write_text(history.atom(
            f"tag:emkay.ai,2026:{S['repo']}/repo/{full}", f"{S['title']}: {name}", f"{url}feeds/{slug(name)}.xml",
            f"{url}c-{name}.html", entries(lambda c, full=full: c["repo"] == full, f"repo/{full}",
                                          lambda night, name=name: f"{url}c-{name}.html#changes")), encoding="utf-8")


def data_cell(fam, m, repo=None, side=None):
    keys, documented = fam.data(m)
    doc = fam.msgs[m]["doc"].get((repo, side)) or {}
    if isinstance(doc.get("data"), dict):
        documented = doc["data"]
    if documented:
        return "<br>".join(f"<code>{esc(k)}</code> {esc(v)}" for k, v in documented.items())
    return ", ".join(f"<code>{esc(k)}</code>" for k in keys) or '<span class="meta">–</span>'


def bus_tables(fam, r):
    name, out = r["name"], []
    sent = dict(r["emits"])
    for m in (r.get("busdoc") or {}).get("emits") or {}:
        sent.setdefault(m, [])
    heard = dict(r["listens"])
    for m in (r.get("busdoc") or {}).get("listens") or {}:
        heard.setdefault(m, [])
    if sent:
        rows = []
        for m in sorted(sent):
            rows.append(f'<tr><td class="msg">{msg_link(fam, m)}</td><td>{esc(fam.description(m, name, "emits") or "")}</td>'
                        f'<td>{data_cell(fam, m, name, "emits")}</td><td>{links(fam.listeners(m), name)}</td>'
                        f'<td>{where(r, sent[m])}</td></tr>')
        out.append('<h2 id="sends">Sends</h2><table><tr><th>Message</th><th>When</th><th>Data</th>'
                   '<th>Heard by</th><th>In the code</th></tr>' + "".join(rows) + "</table>")
    if heard:
        rows = []
        for m in sorted(heard):
            handler = ", ".join(sorted({rec.get("handler") for rec in heard[m] if rec.get("handler")}))
            rows.append(f'<tr><td class="msg">{msg_link(fam, m)}</td><td>{esc(fam.description(m, name, "listens") or "")}</td>'
                        f'<td>{links(fam.senders(m), name)}</td><td><code>{esc(handler)}</code></td>'
                        f'<td>{where(r, heard[m])}</td></tr>')
        out.append('<h2 id="hears">Hears</h2><table><tr><th>Message</th><th>Does</th><th>Sent by</th>'
                   '<th>Handler</th><th>In the code</th></tr>' + "".join(rows) + "</table>")
    if r.get("controlpanel_sends"):
        rows = "".join(f'<tr><td class="msg">{msg_link(fam, m)}</td><td>{esc(info["how"])}</td>'
                       f'<td>{links([x for x in fam.listeners(m)])}</td><td>{where(r, [info])}</td></tr>'
                       for m, info in sorted(r["controlpanel_sends"].items()))
        out.append('<h2 id="panel">Its control-panel page</h2><p>Messages the control panel sends when it draws '
                   'this repo\'s page (<code>controlpanel.json</code>): <code>query</code> fills a block and expects '
                   '<code>&lt;message&gt;.response</code>, <code>send</code> is a button.</p>'
                   f'<table><tr><th>Message</th><th>As</th><th>Heard by</th><th>In the page</th></tr>{rows}</table>')
    if r["dynamic"]:
        rows = "".join(f'<tr><td><code>{esc(d["expr"])}</code></td><td>{esc(d["how"])}</td>'
                       f'<td>{where(r, [d])}</td></tr>' for d in r["dynamic"])
        out.append('<h2 id="dynamic">Names made while running</h2><p>Message names the code builds while it '
                   'runs, so they can\'t be read from the code. <code>docs/bus.yaml</code> names them.</p>'
                   f'<table><tr><th>Expression</th><th>Call</th><th>In the code</th></tr>{rows}</table>')
    return out


def settings_tables(r):
    out = []
    if r["settings"]:
        rows = "".join(
            f'<tr><td><code data-s="{esc(r["name"])}/{esc(s["name"])}">{esc(s["name"])}</code></td><td>{esc(s.get("label") or "")}'
            f'{"<br><span class=meta>" + esc(s["hint"]) + "</span>" if s.get("hint") else ""}</td>'
            f'<td>{esc(s.get("type"))}</td><td><code>{esc(json.dumps(s.get("default"), ensure_ascii=False)) if s.get("default") is not None else ""}</code></td>'
            f'<td>{", ".join("<code>" + esc(o) + "</code>" for o in s.get("options") or [])}</td>'
            f'<td>{esc(s.get("where") or "")}</td></tr>' for s in r["settings"])
        out.append('<h2 id="settings">Settings</h2><p>What a user can change, from the control-panel page '
                   '(<code>controlpanel.json</code>) or <code>settingsmeta.json</code>.</p>'
                   + "".join(settings_preview(r)) +
                   '<table><tr><th>Key</th><th>Label</th><th>Type</th><th>Default</th><th>Choices</th>'
                   f'<th>Stored in</th></tr>{rows}</table>')
    shown = {s["name"] for s in r["settings"]}
    hidden = sorted(k for k in r["settings_read"] if k not in shown)
    if hidden:
        out.append("<p>Also read from the skill's settings, with no field on a page: " +
                   ", ".join(f'<code>{esc(k)}</code>' for k in hidden) + ".</p>")
    if r.get("config"):
        out.append('<h3 id="configuration">Configuration it brings</h3>' + "".join(config_fold(r, c) for c in r["config"]))
    return out


def intents_table(r):
    files = r["locale"]["intent_files"]
    named = r["intents"]
    if not files and not named:
        return []
    names = sorted(set(files) | {n.rsplit(".intent", 1)[0] for n in named})
    counts = r["locale"].get("samples") or {}
    col = (lambda n: f'<td>{counts[n] if n in counts else ""}</td>') if counts else (lambda n: "")
    rows = "".join(f'<tr><td><code>{esc(n)}</code></td><td>{len(files.get(n, []))}</td>{col(n)}</tr>' for n in names)
    head = "<th>Sentences (en-US)</th>" if counts else ""
    return [f'<h2 id="intents">Intents</h2><p>{r["locale"]["vocs"]} vocabularies, {r["locale"]["dialogs"]} dialogs.'
            + (" Sentences: how many the English templates expand to (ovos-spec-tools' <code>expand</code>)."
               if counts else "") + "</p>"
            f'<table><tr><th>Intent</th><th>Languages</th>{head}</tr>{rows}</table>']


#: (repo, file) -> the document's HTML, for the documents shown on the site (filled before the pages are made)
DOCS = {}
RAW = "https://raw.githubusercontent.com/"


def doc_page(r, f):
    return f"doc-{r['name']}--{slug(f)}.html"


def doc_html(r, f):
    """A repo's own markdown document (SPEC.md, docs/…) as clean HTML for the site, read from the clone the
    pages are made from. None when it can't be shown here: not read, or nh3 isn't there to clean it (the
    atlas shows other people's repos on emkay.ai, so nothing of theirs runs as script on its pages)."""
    if nh3 is None or not r.get("path"):
        return None
    src = Path(r["path"]) / f
    try:
        text = src.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    ref = r.get("commit") or r.get("branch") or "main"
    here = posixpath.dirname(f)

    def target(url, picture=False):
        """A link or picture in the document, made to work on the site: the repo's other documents are
        pages here, the rest of its files are on GitHub."""
        if re.match(r"^([a-z][a-z0-9+.-]*:|#|//)", url, re.I):
            return url
        path, _, frag = url.partition("#")
        path = path.lstrip("/") if path.startswith("/") else posixpath.normpath(posixpath.join(here, path))
        frag = "#" + frag if frag else ""
        if not picture and path in r["specs"]:
            return doc_page(r, path) + frag
        return (f"{RAW}{r['full']}/{ref}/{path}" if picture else f"{GH}{r['full']}/blob/{ref}/{path}") + frag

    body = markdown.markdown(text, extensions=["tables", "fenced_code", "toc", "sane_lists"])
    body = re.sub(r'(<img\b[^>]*?\bsrc=")([^"]*)"',
                  lambda m: m.group(1) + html.escape(target(html.unescape(m.group(2)), True)) + '"', body)
    body = re.sub(r'(<a\b[^>]*?\bhref=")([^"]*)"',
                  lambda m: m.group(1) + html.escape(target(html.unescape(m.group(2)))) + '"', body)
    attrs = {k: set(v) for k, v in nh3.ALLOWED_ATTRIBUTES.items()}
    for tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
        attrs.setdefault(tag, set()).add("id")
    attrs.setdefault("img", set()).update({"src", "alt", "title", "width", "height"})
    attrs.setdefault("a", set()).update({"href", "title"})
    for tag in ("td", "th"):
        attrs.setdefault(tag, set()).add("align")
    body = nh3.clean(body, attributes=attrs, url_schemes={"http", "https", "mailto"})
    return body.replace("<pre>", '<pre translate="no">').replace("<code>", '<code translate="no">')


#: a document opens in a window over the page (ctrl-click, middle click: its own page)
DOC_JS = r"""<script>
(function () {
  if (window.__mddoc) return;
  window.__mddoc = 1;
  var dlg;
  function box() {
    if (dlg) return dlg;
    dlg = document.createElement("dialog");
    dlg.className = "mddialog";
    dlg.innerHTML = '<div class="bar"><code></code><a class="gh" target="_blank" rel="noopener">Open on GitHub ↗</a>' +
      '<a class="own">Its own page</a><button type="button" aria-label="Close">×</button></div><div class="body"></div>';
    dlg.querySelector("button").addEventListener("click", function () { dlg.close(); });
    dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });
    document.body.appendChild(dlg);
    return dlg;
  }
  function open(href, name) {
    var d = box(), body = d.querySelector(".body");
    d.querySelector("code").textContent = name;
    d.querySelector("a.own").href = href;
    body.innerHTML = '<p class="meta">Loading …</p>';
    if (!d.open) d.showModal();
    fetch(href).then(function (r) { if (!r.ok) throw r; return r.text(); }).then(function (t) {
      var doc = new DOMParser().parseFromString(t, "text/html"), md = doc.querySelector(".mddoc"),
          gh = doc.querySelector("a.docgh"), what = doc.querySelector(".docname");
      body.innerHTML = "";
      if (md) body.appendChild(document.importNode(md, true));
      if (gh) d.querySelector("a.gh").href = gh.getAttribute("href");
      if (what) d.querySelector("code").textContent = what.textContent;
      body.scrollTop = 0;
    }).catch(function () { location.href = href; });
  }
  document.addEventListener("click", function (e) {
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || !window.HTMLDialogElement) return;
    var a = e.target.closest("a");
    if (!a) return;
    var href = a.getAttribute("href") || "", inside = dlg && dlg.contains(a);
    if (inside && href.charAt(0) === "#") {          // a heading in the same document
      e.preventDefault();
      var to = dlg.querySelector('.body [id="' + decodeURIComponent(href.slice(1)).replace(/"/g, "") + '"]');
      if (to) to.scrollIntoView({block: "start"});
      return;
    }
    if (a.classList.contains("doc") || (inside && /^doc-[^/]+\.html(#.*)?$/.test(href))) {
      e.preventDefault();
      open(href.split("#")[0], a.textContent);
    }
  });
})();
</script>"""


def contracts(r):
    if not r["specs"]:
        return []
    items = []
    for s in r["specs"]:
        if (r["name"], s) in DOCS:
            items.append(f'<li><a class="doc" href="{esc(doc_page(r, s))}">{esc(s)}</a> '
                         f'<a class="meta" href="{esc(gh_link(r, s))}" title="{esc(s)} on GitHub">↗</a></li>')
        else:
            items.append(f'<li><a href="{esc(gh_link(r, s))}">{esc(s)}</a></li>')
    return ['<h2 id="contracts">Contracts and documents</h2><ul>' + "".join(items) + "</ul>"
            + (DOC_JS if any((r["name"], s) in DOCS for s in r["specs"]) else "")]


# ----------------------------------------------------------------------------- the overview pages

#: the order kinds are shown in on the components page
KIND_ORDER = ["app / tool", "GUI client", "library", "pipeline plugin", "PHAL plugin", "home brand plugin",
              "calendar plugin", "audio transformer", "utterance transformer", "dialog transformer",
              "TTS plugin", "STT plugin", "wake word plugin", "persona", "solver plugin", "media plugin",
              "skill", "adventure plugin", "teacher data"]


def langs_cell(r):
    n = len(r["locale"]["languages"]) or ""
    url = localize_url(r)
    return f'<a href="{esc(url)}" title="translated on OVOS Localize">{n or "Localize"}</a>' if url else str(n)


def component_row(r, kind=False, chans=None):
    p = r["pyproject"] or {}
    icon = (f'<img src="images/repos/{esc(r["name"])}{Path(r["icon"]).suffix}" width="40" alt="">'
            if r.get("icon") else "")
    summary = p.get("summary") or r.get("about") or ""
    n_msgs = len(set(r["emits"]) | set(r["listens"]))
    k = f'<td><span class="kind">{esc(p.get("kind") or "app / tool")}</span></td>' if kind else ""
    cs = "".join(f' data-c-{esc(c)}="{esc(v)}"' for c, v in (chans or {}).items())
    tr = f'<tr data-k="{slug(p.get("kind") or "app / tool")}"{cs}>' if kind else "<tr>"
    ch = '<td class="ch"></td>' if chans is not None else ""
    return (f'{tr}<td>{icon}</td><td><a href="c-{esc(r["name"])}.html">{esc(r["name"])}</a>'
            f'<br><span class="meta">{esc(summary)}</span></td>{k}<td>{esc(p.get("version") or "")}</td>'
            f'{ch}<td>{n_msgs or ""}</td><td>{langs_cell(r)}</td></tr>')


#: the components page grouped by owner: the kind chips show one kind at a time (#kind=… in the address)
KIND_JS = """<script>
(function () {
  var want = {kind: "", channel: ""};
  function read() {
    var h = location.hash.slice(1);
    if (h && !/^(kind|channel)=/.test(h)) return false;      // a jump to an owner keeps the filter
    want = {kind: "", channel: ""};
    h.split("&").forEach(function (p) { var kv = p.split("="); if (kv[0] in want) want[kv[0]] = decodeURIComponent(kv[1] || ""); });
    return true;
  }
  function href(k, v) {
    var w = {kind: want.kind, channel: want.channel}; w[k] = v;
    var parts = [];
    if (w.kind) parts.push("kind=" + encodeURIComponent(w.kind));
    if (w.channel) parts.push("channel=" + encodeURIComponent(w.channel));
    return "#" + (parts.join("&") || "kind=");
  }
  function show() {
    if (!read()) return;
    var k = want.kind, c = want.channel;
    document.querySelectorAll("tr[data-k]").forEach(function (tr) {
      var range = c ? tr.getAttribute("data-c-" + c) : null;
      tr.hidden = (!!k && tr.dataset.k !== k) || (!!c && range === null);
      var cell = tr.querySelector("td.ch");
      if (cell) cell.textContent = range || "";
    });
    document.querySelectorAll("th.ch, td.ch").forEach(function (x) { x.style.display = c ? "" : "none"; });
    document.querySelectorAll("section.owner").forEach(function (s) {
      var any = !!s.querySelector("tr[data-k]:not([hidden])");
      s.hidden = !any;
      var a = document.querySelector('p.owners a[href="#' + s.id + '"]');
      if (a) a.hidden = !any;
    });
    document.querySelectorAll("p.kinds a[data-k]").forEach(function (a) {
      a.classList.toggle("on", a.dataset.k === k); a.setAttribute("href", href("kind", a.dataset.k)); });
    document.querySelectorAll("p.kinds a[data-c]").forEach(function (a) {
      a.classList.toggle("on", a.dataset.c === c); a.setAttribute("href", href("channel", a.dataset.c)); });
  }
  window.addEventListener("hashchange", show);
  show();
})();
</script>"""

def owner_of(r):
    return r.get("family") if r.get("family") not in (None, "extra") else r["full"].split("/")[0]


def components_page(fam):
    intro = (f"<p>Every repo {S['the_family']} is made of: {len(fam.repos)} in all, read from their code on "
             f"{esc(fam.made)}. The kind comes from the package's entry points. Click one for its settings, "
             "intents, bus messages and contracts.</p>")
    kind_of = lambda r: (r["pyproject"] or {}).get("kind") or "app / tool"
    if S["group"] == "owner":
        groups = defaultdict(list)
        for r in fam.repos.values():
            groups[owner_of(r)].append(r)
        first = list(S["owners"])
        owners = sorted(groups, key=lambda o: (first.index(o) if o in first else len(first), -len(groups[o]), o.lower()))
        count = defaultdict(int)
        for r in fam.repos.values():
            count[kind_of(r)] += 1
        kinds = sorted(count, key=lambda k: (KIND_ORDER.index(k) if k in KIND_ORDER else 99, k))
        b = ["<h1>Components</h1>", intro,
             '<p class="kinds">Show: <a href="#kind=" data-k="">all</a>'
             + "".join(f'<a href="#kind={slug(k)}" data-k="{slug(k)}">{esc(k)} ({count[k]})</a>' for k in kinds)
             + "</p>",
             ('<p class="kinds chans">Channel: <a href="#channel=" data-c="">every repo</a>'
              + "".join(f'<a href="#channel={esc(c)}" data-c="{esc(c)}" title="What an OpenVoiceOS install on the {esc(c)} '
                        f'channel gets">{esc(c)} ({sum(1 for r in fam.repos.values() if c in fam.channels_of(r))})</a>'
                        for c in fam.channels) + "</p>") if fam.channels else "",
             '<p class="owners">' + " · ".join(f'<a href="#{slug(o)}">{esc(S["owners"].get(o) or o)} ({len(groups[o])})</a>'
                                for o in owners) + "</p>"]
        for o in owners:
            rs = sorted(groups[o], key=lambda r: (KIND_ORDER.index(kind_of(r)) if kind_of(r) in KIND_ORDER else 99,
                                                  kind_of(r), r["name"].lower()))
            b.append(f'<section class="owner" id="{slug(o)}"><h2>{esc(S["owners"].get(o) or o)}</h2>'
                     f'<p class="meta"><a href="{GH}{esc(o)}">github.com/{esc(o)}</a></p>'
                     '<table><tr><th></th><th>Repo</th><th>Kind</th><th>Version</th>'
                     + ('<th class="ch">In the channel</th>' if fam.channels else "") + '<th>Messages</th>'
                     f'<th>Languages</th></tr>{"".join(component_row(r, True, fam.channels_of(r) if fam.channels else None) for r in rs)}</table></section>')
        b.append(KIND_JS)
        return "\n".join(b)
    groups = defaultdict(list)
    for r in fam.repos.values():
        groups[kind_of(r)].append(r)
    kinds = sorted(groups, key=lambda k: (KIND_ORDER.index(k) if k in KIND_ORDER else 99, k))
    b = ["<h1>Components</h1>", intro,
         "<p>" + " · ".join(f'<a href="#{slug(k)}">{esc(k)} ({len(groups[k])})</a>' for k in kinds) + "</p>"]
    for k in kinds:
        rows = "".join(component_row(r) for r in sorted(groups[k], key=lambda r: r["name"]))
        b.append(f'<h2 id="{slug(k)}">{esc(k)}</h2><table><tr><th></th><th>Repo</th><th>Version</th>'
                 f'<th>Messages</th><th>Languages</th></tr>{rows}</table>')
    return "\n".join(b)


def numbers(fam):
    """What the made pages hold, in numbers – {{repos}} and the like in README.md and docs/ are these."""
    ws = [h for h in health(fam)]
    uses = [r for r in fam.repos.values() if r["emits"] or r["listens"] or r["dynamic"]]
    described = [r for r in uses if r.get("busdoc") and not r["busdoc"].get("error")]
    kinds = defaultdict(int)
    for r in fam.repos.values():
        kinds[(r["pyproject"] or {}).get("kind") or "app / tool"] += 1
    return {
        "made": fam.made,
        "repos": len(fam.repos),
        "owners": len({owner_of(r) for r in fam.repos.values()}),
        "messages": len(fam.msgs),
        "namespaces": len({namespace(m) for m in fam.msgs}),
        "settings": sum(len(r["settings"]) for r in fam.repos.values()),
        "skills": kinds.get("skill", 0),
        "plugins": sum(n for k, n in kinds.items() if "plugin" in k),
        "uses_bus": len(uses),
        "described": len(described),
        "own_bus_yaml": sum(1 for r in described if not r.get("busdoc_from") or r["busdoc_from"]["own"]),
        "from_spec": sum(1 for r in described if r.get("busdoc_from")),
        "described_msgs": sum(1 for m in fam.msgs if fam.description(m)),
        "languages": len({l for r in fam.repos.values() for l in r["locale"]["languages"]}),
        "python_files": sum(r["files"]["python"] for r in fam.repos.values()),
        "findings": sum(1 for h in ws if h["level"] == "warn"),
        "notes": sum(1 for h in ws if h["level"] == "note"),
        "nobody_listens": sum(h["count"] for h in ws if "nobody" in h["what"] and "listens" in h["what"]),
        "nobody_sends": sum(h["count"] for h in ws if "nobody" in h["what"] and "sends" in h["what"]),
        "spec_stale": sum(h["count"] for h in ws if "not seen in the code" in h["what"]),
        "spec_missing": sum(h["count"] for h in ws if "in the code, not in" in h["what"]),
    }


def fill(text, n):
    """{{repos}} -> 671, so a written page can say what the made pages hold."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: f"{n[m.group(1)]:,}".replace(",", " ")
                  if isinstance(n.get(m.group(1)), int) else str(n.get(m.group(1), m.group(0))), text)


def bus_page(fam):
    spaces = defaultdict(list)
    for m in fam.msgs:
        spaces[namespace(m)].append(m)
    ours = sorted(s for s in spaces if not all(fam.is_ovos(m) for m in spaces[s]))
    ovos = sorted(s for s in spaces if s not in ours)
    row = lambda s: (f'<tr><td><a href="bus-{slug(s)}.html"><code>{esc(s)}</code></a></td><td>{len(spaces[s])}</td>'
                     f'<td>{links(sorted({x for m in spaces[s] for x in fam.senders(m)}))}</td>'
                     f'<td>{links(sorted({x for m in spaces[s] for x in fam.listeners(m)}))}</td></tr>')
    head = "<tr><th>Namespace</th><th>Messages</th><th>Sent by</th><th>Heard by</th></tr>"
    return "\n".join([
        "<h1>Bus messages</h1>",
        f"<p>Every message {S['family']} sends or listens to on the OpenVoiceOS bus – {len(fam.msgs)} in all, "
        f"read from the code and from {S['bus_from']}. A message is a type (its name), "
        "data and a context; how the bus works is in OpenVoiceOS' own "
        f'<a href="{OVOS_MANUAL}100-bus_service/">technical manual</a>.</p>',
        "<h2>The family's own</h2><table>" + head + "".join(row(s) for s in ours) + "</table>"
        if S["outside"] else "<table>" + head + "".join(row(s) for s in ours) + "</table>",
    ] + ([
        "<h2>OpenVoiceOS' messages the family uses</h2>",
        f'<p>These belong to OpenVoiceOS and are described in its <a href="{OVOS_MESSAGES}">message spec</a>; '
        "here is only who in the family uses them.</p><table>" + head + "".join(row(s) for s in ovos) + "</table>",
    ] if ovos else [])), spaces


def namespace_page(fam, space, msgs):
    msgs = sorted(msgs)
    ovos = all(fam.is_ovos(m) for m in msgs)
    b = [f"<h1><code>{esc(space)}</code></h1>"]
    if ovos:
        b.append(f'<p>OpenVoiceOS\' own messages – see its <a href="{OVOS_MESSAGES}">message spec</a>. '
                 f"Below is who in {S['the_family']} sends and hears them.</p>")
    b.append(flow_diagram(fam, msgs))
    for m in msgs:
        desc = fam.description(m)
        keys, documented = fam.data(m)
        rows = [("Sent by", links(fam.senders(m))), ("Heard by", links(fam.listeners(m)))]
        other = fam.counterpart(m)
        if other:
            name = (f'<a href="bus-{slug(namespace(other))}.html#{slug(other)}"><code>{esc(other)}</code></a>'
                    if other in fam.msgs else f"<code>{esc(other)}</code>")
            rows.append(("Also on the bus as", f'{name} – <a href="{SPEC_TOOLS}">ovos-bus-client bridges the two names</a>, '
                                               "so the senders and listeners above count both"))
        sp = fam.spec_of(m)
        if sp and sp.get("spec"):
            rows.append(("Defined in", f'<a href="{SPECS}">{esc(sp["spec"])}</a> · '
                                       f'<code>SpecMessage.{esc(sp["name"])}</code> in ovos-spec-tools'))
        if documented:
            rows.append(("Data", "<br>".join(f"<code>{esc(k)}</code> {esc(v)}" for k, v in documented.items())))
        elif keys:
            rows.append(("Data keys seen", ", ".join(f"<code>{esc(k)}</code>" for k in keys)))
        for (repo, side), info in sorted(fam.msgs[m]["doc"].items()):
            for k in ("reply", "example"):
                if info.get(k):
                    rows.append((k.capitalize(), f"<code>{esc(json.dumps(info[k], ensure_ascii=False) if not isinstance(info[k], str) else info[k])}</code>"))
        code = []
        for repo, recs in sorted(fam.msgs[m]["emits"].items()):
            if repo == PANEL:
                for owner in sorted({x["repo"] for x in recs}):
                    rs = [x for x in recs if x["repo"] == owner]
                    code.append(f'sent by the control-panel page of <a href="c-{owner}.html">{esc(owner)}</a> '
                                f'{where(fam.repos[owner], rs, 1)}')
            elif recs:
                code.append(f'sent in <a href="c-{repo}.html">{esc(repo)}</a> {where(fam.repos[repo], recs, 2)}')
        for repo, recs in sorted(fam.msgs[m]["listens"].items()):
            if recs:
                code.append(f'heard in <a href="c-{repo}.html">{esc(repo)}</a> {where(fam.repos[repo], recs, 2)}')
        if code:
            rows.append(("In the code", "<br>".join(code)))
        cls = ' class="ovos"' if fam.is_ovos(m) else ""
        b.append(f'<h2 id="{slug(m)}"{cls}><code>{esc(m)}</code></h2>' + (f"<p>{esc(desc)}</p>" if desc else "") +
                 "<table>" + "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows) + "</table>")
    return "\n".join(b)


def settings_page(fam):
    b = ["<h1>Settings and configuration</h1>",
         f"<p>Every setting a user can change in {S['family']}, from the control-panel pages "
         "(<code>controlpanel.json</code>) and <code>settingsmeta.json</code>, and the <code>mycroft.conf</code> "
         f'{S["config_from"]}. How OpenVoiceOS\' configuration is layered is in its '
         f'<a href="{OVOS_MANUAL}110-config/">technical manual</a>.</p>']
    with_settings = [r for r in sorted(fam.repos.values(), key=lambda r: r["name"]) if r["settings"]]
    with_conf = [(r, c) for r in sorted(fam.repos.values(), key=lambda r: r["name"]) for c in r.get("config") or []]
    n_set = sum(len(r["settings"]) for r in with_settings)
    b.append(f'<p class="meta">{n_set} settings in {len(with_settings)} components, and {len(with_conf)} configuration file{"" if len(with_conf) == 1 else "s"}. '
             "Everything is folded: open the one you want, or filter.</p>"
             '<p><input type="search" id="setfilter" class="filter" placeholder="Filter: a component, a key, a value …" '
             'aria-label="Filter settings and configuration"> <button type="button" id="setopen">Open all shown</button></p>')
    b.append(f'<h2 id="settings">Settings per component ({len(with_settings)})</h2>'
             "<p>What a user can change, as its control-panel page shows it.</p>")
    for r in with_settings:
        names = list(dict.fromkeys(s["name"] for s in r["settings"]))
        keys = ", ".join(names[:6]) + (" …" if len(names) > 6 else "")
        rows = "".join(
            f'<tr><td><code data-s="{esc(r["name"])}/{esc(s["name"])}">{esc(s["name"])}</code></td><td>{esc(s.get("label") or "")}</td>'
            f'<td>{esc(s.get("type"))}</td><td><code>{esc(json.dumps(s.get("default"), ensure_ascii=False)) if s.get("default") is not None else ""}</code></td>'
            f'<td>{esc(s.get("where") or "")}</td></tr>' for s in r["settings"])
        b.append(f'<details class="fold" id="set-{slug(r["name"])}"><summary><b>{esc(r["name"])}</b> '
                 f'<span class="meta">{len(r["settings"])} · {esc(keys)}</span></summary>'
                 + "".join(settings_preview(r)) +
                 f'<table><tr><th>Key</th><th>Label</th><th>Type</th><th>Default</th><th>Stored in</th></tr>{rows}</table>'
                 f'<p><a href="c-{esc(r["name"])}.html#settings">Its page →</a></p></details>')
    if with_conf:
        b.append(f'<h2 id="configuration">Configuration files ({len(with_conf)})</h2>'
                 "<p>The <code>mycroft.conf</code> and other configuration a component brings. Folded, with its top-level "
                 "keys shown, since some are long.</p>")
        for r, c in with_conf:
            b.append(config_fold(r, c, link=True))
    b.append(FOLD_JS)
    return "\n".join(b)


def config_fold(r, c, link=False):
    """One configuration file, folded: its top-level keys in the summary, the JSON when opened."""
    data = c["data"]
    text = json.dumps(data, indent=2, ensure_ascii=False)
    keys = list(data) if isinstance(data, dict) else []
    shown = ", ".join(keys[:8]) + (f" … +{len(keys) - 8}" if len(keys) > 8 else "")
    who = (f'<b><a href="c-{esc(r["name"])}.html">{esc(r["name"])}</a></b> · ' if link else "")
    return (f'<details class="fold" id="conf-{slug(r["name"] + c["file"])}"><summary>{who}<code>{esc(c["file"])}</code> '
            f'<span class="meta">{text.count(chr(10)) + 1} lines{" · " + esc(shown) if shown else ""}</span></summary>'
            f'<pre><code>{esc(text)}</code></pre></details>')


FOLD_JS = """<script>
(function () {
  var box = document.getElementById("setfilter"), all = document.getElementById("setopen");
  if (!box) return;
  var folds = Array.prototype.slice.call(document.querySelectorAll("details.fold"));
  box.addEventListener("input", function () {
    var q = box.value.trim().toLowerCase();
    folds.forEach(function (d) { d.hidden = q && d.textContent.toLowerCase().indexOf(q) < 0; });
  });
  all.addEventListener("click", function () {
    var shown = folds.filter(function (d) { return !d.hidden; }), open = shown.some(function (d) { return !d.open; });
    shown.forEach(function (d) { d.open = open; });
    all.textContent = open ? "Close all" : "Open all shown";
  });
  if (location.hash) { var d = document.getElementById(location.hash.slice(1)); if (d && d.tagName === "DETAILS") d.open = true; }
})();
</script>"""


# ----------------------------------------------------------------------------- health

_HEALTH = {}
NO_DOC = "no docs/bus.yaml"


def where_doc(r):
    """Where a repo's messages are described: its docs/bus.yaml, or a page of the message spec."""
    src = r.get("busdoc_from")
    if src and not src["own"]:
        return "the message spec"
    if src:
        return "docs/bus.yaml or the message spec"
    return "docs/bus.yaml"


def health(fam):
    """Where the code and docs/bus.yaml don't agree, and messages nobody answers."""
    if id(fam) in _HEALTH:
        return _HEALTH[id(fam)]
    out = []

    def add(repo, what, items, level="warn"):
        if items:
            shown = ", ".join(f"<code>{esc(i)}</code>" for i in items[:12])
            more = f' <span class="meta">+{len(items) - 12}</span>' if len(items) > 12 else ""
            out.append({"repo": repo, "what": what, "level": level, "count": len(items), "html": shown + more,
                        "items": list(items)})

    for name, r in sorted(fam.repos.items()):
        if pypi_state(r)[0] == "missing":
            out.append({"repo": name, "what": "not on PyPI", "level": "note", "count": 1,
                        "html": f'<code>{esc(r["pyproject"]["package"])}</code> can\'t be installed with pip; '
                                "OpenVoiceOS' installer and Klondike's checks need it there"})
    for name, r in sorted(fam.repos.items()):
        found = (r.get("locale") or {}).get("lint") or {}
        add(name, "locale/ breaks the spec (ovos-spec-lint, errors)", found.get("errors") or [], "warn")
        add(name, "locale/ – ovos-spec-lint's warnings", found.get("warnings") or [], "note")

    for name, r in sorted(fam.repos.items()):
        uses_bus = r["emits"] or r["listens"] or r["dynamic"]
        doc = r.get("busdoc")
        if uses_bus and not doc:
            out.append({"repo": name, "what": NO_DOC, "level": "warn" if S["outside"] else "note", "count": 1,
                        "html": f'{len(set(r["emits"]) | set(r["listens"]))} messages to describe – '
                                f'<code>python tools/draft_bus.py</code> drafts it'})
            continue
        if not doc:
            continue
        if doc.get("error"):
            out.append({"repo": name, "what": "docs/bus.yaml can't be read", "level": "warn", "count": 1,
                        "html": esc(doc["error"])})
            continue
        for side, label in (("emits", "sent"), ("listens", "heard")):
            code = set(r[side])
            documented = set(doc.get(side) or {})
            # described where the question is: what this repo hears with its `reply`, and what it asks
            answers = {m + ".response" for m, info in (doc.get("listens" if side == "emits" else "emits") or {}).items()
                       if side == "listens" or (isinstance(info, dict) and info.get("reply"))}
            described = documented | answers
            add(name, f"{label} in the code, not in {where_doc(r)}",
                sorted(c for c in code - described
                       if not any(pattern(d) and pattern(d).match(c) for d in described)
                       # ovos.noise.{what}, with the names it can be written out
                       and not (pattern(c) and any(pattern(c).match(d) for d in described))
                       # the same message under its other name (speak, ovos.utterance.speak)
                       and fam.counterpart(c) not in documented))
            suffixes = set(r.get("listens_suffix") or {}) if side == "listens" else set()
            gone = sorted(m for m in documented - code
                          if not any(pattern(c) and pattern(c).match(m) for c in code)
                          and not (pattern(m) and any(pattern(m).match(c) for c in code))
                          and not any(m.endswith("." + x) for x in suffixes)
                          and not (side == "emits" and m in (r.get("implied") or []))
                          # an answer sent by a helper (self._answer(message, …)): the question is still heard
                          and not (side == "emits" and m.endswith(".response") and m[:-9] in r["listens"])
                          # heard by its prefix (topic.startswith("ovos.screen.settings."))
                          and not (side == "listens" and any(m.startswith(x) for x in r.get("prefixes") or [])))
            add(name, f"in {where_doc(r)} as {label}, not seen in the code" +
                (" (the code also builds names while running – check them)" if r["dynamic"] else ""),
                gone, "note" if r["dynamic"] else "warn")
            blank = sorted(m for m, info in (doc.get(side) or {}).items()
                           if not (isinstance(info, dict) and (info.get("when") or info.get("does")) and
                                   not str(info.get("when") or info.get("does")).startswith("TODO"))
                           and not isinstance(info, str))
            add(name, f"{label}, with no description in {where_doc(r)}", blank)

    # messages of the family's own that nobody answers
    for m, info in sorted(fam.msgs.items()):
        if fam.is_ovos(m) or "{" in m:
            continue
        senders, listeners = fam.senders(m), fam.listeners(m)
        if senders and not listeners and not m.endswith(".response"):
            for s in senders:
                if s == PANEL:
                    for owner in sorted({x["repo"] for x in info["emits"].get(PANEL, [])}):
                        add(owner, "its control-panel page sends it, but nobody listens", [m], "warn")
                else:
                    add(s, f"sent, but nobody in {S['family']} listens", [m], "note")
        if listeners and not senders:
            for l in listeners:
                add(l, f"heard, but nobody in {S['family']} sends it", [m], "note")
    # one line per repo and kind of finding
    merged = {}
    for h in out:
        key = (h["repo"], h["what"])
        if key in merged and h["html"].startswith("<code>"):
            merged[key]["html"] += ", " + h["html"]
            merged[key]["count"] += h["count"]
            if h.get("items"):       # the issues in the repos list every one (tools/issues.py)
                merged[key]["items"] = (merged[key].get("items") or []) + h["items"]
        else:
            merged[key] = dict(h)
    _HEALTH[id(fam)] = list(merged.values())
    return _HEALTH[id(fam)]


def health_page(fam):
    items = health(fam)
    missing = [h for h in items if h["what"] == NO_DOC]
    documented = sum(1 for r in fam.repos.values() if r.get("busdoc") and not r["busdoc"].get("error"))
    uses = sum(1 for r in fam.repos.values() if r["emits"] or r["listens"] or r["dynamic"])
    b = ["<h1>Health</h1>",
         S["health_intro"] or
         "<p>Where the code and the repos' own <code>docs/bus.yaml</code> don't agree, and messages of the "
         "family's own that nobody answers. Every emkay-voice repo that uses the bus has a "
         '<code>docs/bus.yaml</code> (<a href="https://github.com/emkay-voice/design/blob/main/guide/bus.md">'
         "the design guide</a>); this page is how the manual stays true.</p>",
         f'<table><tr><th>Repos that use the bus</th><td>{uses}</td></tr>'
         f'<tr><th>… {"with docs/bus.yaml" if S["outside"] else "described"}</th><td>{documented}</td></tr>'
         f'<tr><th>Findings</th><td>{sum(1 for h in items if h["level"] == "warn")} to fix, '
         f'{sum(1 for h in items if h["level"] == "note")} to look at</td></tr></table>',
         '<p><span class="warn">To fix</span>: the description is missing or wrong. '
         f'<span class="meta">To look at</span>: may be right (a message for something outside {S["family"]}, '
         "or a name built while running).</p>"]
    by_repo = defaultdict(list)
    for h in items:
        if h["what"] != NO_DOC:
            by_repo[h["repo"]].append(h)
    for repo in sorted(by_repo):
        b.append(f'<h2 id="{slug(repo)}"><a href="c-{repo}.html">{esc(repo)}</a></h2><ul>' + "".join(
            f'<li class="{"warn" if h["level"] == "warn" else "meta"}">{esc(h["what"])}: {h["html"]}</li>'
            for h in by_repo[repo]) + "</ul>")
    if missing:
        b.append(f'<h2 id="no-bus-yaml">Not described yet ({len(missing)})</h2><p>' +
                 ", ".join(f'<a href="c-{h["repo"]}.html">{esc(h["repo"])}</a>' for h in missing) + "</p>")
    return "\n".join(b)


# ----------------------------------------------------------------------------- search

#: the groups on the results page, in this order
GROUPS = ["Chapters", "Components", "Bus messages", "Settings"]


def plain(htm):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", htm))).strip()


def search_index(fam, pages):
    """Everything worth finding, each with where it lives: g (group), t (title), u (link),
    w (where, shown beside the title), x (text shown), k (more words it is found by)."""
    out = []
    for path, name, title in [(ROOT / "README.md", CONTENTS_PAGE(), "Contents")] + list(pages):
        body = render(fill(path.read_text(encoding="utf-8"), numbers(fam)))
        parts = re.split(r'<h2 id="([^"]+)">(.*?)</h2>', body)
        out.append({"g": "Chapters", "t": title, "u": name, "w": "", "x": plain(parts[0])[:220]})
        for i in range(1, len(parts) - 2, 3):
            text = plain(parts[i + 2])
            out.append({"g": "Chapters", "t": plain(parts[i + 1]), "u": f"{name}#{parts[i]}", "w": title,
                        "x": text[:220], "k": text[220:1500]})
    for r in fam.repos.values():
        p = r["pyproject"] or {}
        out.append({"g": "Components", "t": r["name"], "u": f"c-{r['name']}.html", "w": p.get("kind") or "",
                    "x": (p.get("summary") or r.get("about") or "")[:220],
                    "k": " ".join([r["full"], p.get("package") or "", " ".join(r.get("topics") or []),
                                   " ".join((p.get("entry_points") or {}).keys())])})
    for m in fam.msgs:
        senders, listeners = fam.senders(m), fam.listeners(m)
        if not senders and not listeners:
            continue
        who = ("sent by " + ", ".join(senders) if senders else "") + \
              ("; heard by " + ", ".join(listeners) if listeners else "")
        out.append({"g": "Bus messages", "t": m, "u": f"bus-{slug(namespace(m))}.html#{slug(m)}",
                    "w": "OpenVoiceOS" if fam.is_ovos(m) else namespace(m),
                    "x": (fam.description(m) or who.strip("; "))[:220], "k": who})
    for r in fam.repos.values():
        for st in r["settings"]:
            out.append({"g": "Settings", "t": st["name"], "u": f"c-{r['name']}.html#settings", "w": r["name"],
                        "x": " · ".join(str(x) for x in (st.get("label"), st.get("type"), st.get("where")) if x)[:220],
                        "k": " ".join(str(o) for o in st.get("options") or [])})
    return out


SEARCH_JS = """<script>
(function () {
  var groups = %s, q = new URLSearchParams(location.search).get("q") || "";
  var box = document.getElementById("q"), out = document.getElementById("hits");
  box.value = q;
  document.querySelectorAll("form.find input").forEach(function (i) { i.value = q; });
  function esc(s) { return String(s || "").replace(/[&<>"]/g, function (c) { return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]; }); }
  function mark(s, terms) {
    s = esc(s);
    terms.forEach(function (t) { if (t) s = s.replace(new RegExp("(" + t.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\\\$&") + ")", "ig"), "<mark>$1</mark>"); });
    return s;
  }
  function score(e, terms) {
    var t = e.t.toLowerCase(), all = (e.t + " " + e.w + " " + e.x + " " + (e.k || "")).toLowerCase(), n = 0;
    for (var i = 0; i < terms.length; i++) {
      var w = terms[i];
      if (all.indexOf(w) < 0) return 0;
      n += t === w ? 100 : t.indexOf(w) === 0 ? 40 : t.indexOf(w) >= 0 ? 20 : (e.x || "").toLowerCase().indexOf(w) >= 0 ? 5 : 1;
    }
    return n - t.length / 100;
  }
  function show(index) {
    var terms = q.toLowerCase().split(/\\s+/).filter(Boolean);
    if (!terms.length) { out.innerHTML = "<p>Type a message, a repo, a setting or a word.</p>"; return; }
    var by = {}, total = 0;
    index.forEach(function (e) { var s = score(e, terms); if (s > 0) { (by[e.g] = by[e.g] || []).push([s, e]); total++; } });
    if (!total) { out.innerHTML = "<p>Nothing found for <b>" + esc(q) + "</b>.</p>"; return; }
    // the group with the best hit first: a message name finds Bus messages before the chapters
    var order = groups.filter(function (g) { return by[g]; }).map(function (g) {
      by[g].sort(function (a, b) { return b[0] - a[0]; });
      return [by[g][0][0], g];
    }).sort(function (a, b) { return b[0] - a[0]; }).map(function (x) { return x[1]; });
    var html = "<p class='meta'>" + total + " found, grouped by where they are: " + order.map(function (g) {
      return "<a href='#g-" + g.replace(/ /g, "-") + "'>" + esc(g) + " (" + by[g].length + ")</a>";
    }).join(" · ") + "</p>";
    order.forEach(function (g) {
      var hits = by[g];
      html += "<section class='hits' id='g-" + g.replace(/ /g, "-") + "'><h2>" + esc(g) + " <small>" + hits.length + "</small></h2>";
      hits.forEach(function (h, i) {
        var e = h[1];
        html += "<div class='hit'" + (i >= 8 ? " hidden" : "") + "><a href='" + esc(e.u) + "' translate='no'>" + mark(e.t, terms) +
                "</a><span class='where'>" + esc(e.w) + "</span><p>" + mark(e.x, terms) + "</p></div>";
      });
      if (hits.length > 8) html += "<button class='more' type='button'>Show all " + hits.length + "</button>";
      html += "</section>";
    });
    out.innerHTML = html;
    out.querySelectorAll(".more").forEach(function (b) {
      b.onclick = function () { b.parentNode.querySelectorAll(".hit[hidden]").forEach(function (h) { h.hidden = false; }); b.remove(); };
    });
  }
  fetch("search.json").then(function (r) { return r.json(); }).then(show)
    .catch(function () { out.innerHTML = "<p>The search index couldn't be loaded.</p>"; });
})();
</script>"""


def search_page():
    return ('<h1>Search</h1><form class="bigfind" action="search.html" role="search">'
            '<input id="q" name="q" type="search" autofocus placeholder="A message, a repo, a setting, a word…"></form>'
            '<div id="hits"></div>' + SEARCH_JS % json.dumps(GROUPS))


# ----------------------------------------------------------------------------- main

def main():
    if not CATALOG.exists():
        sys.exit("No data/catalog.json – run tools/scan.py first.")
    fam = Family(json.loads(CATALOG.read_text(encoding="utf-8")))
    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir()
    shutil.copytree(ROOT / "images", SITE / "images")
    (SITE / "images" / "repos").mkdir(exist_ok=True)
    for r in fam.repos.values():
        src = Path(r.get("path") or "") / (r.get("icon") or "")
        if r.get("icon") and src.is_file():
            shutil.copy(src, SITE / "images" / "repos" / f'{r["name"]}{src.suffix}')
        else:
            r["icon"] = None

    pages = chapters()
    lead = [(None, "index.html", "Map"), (None, "contents.html", "Contents")] if S["universe"] else \
        [(None, "index.html", "Contents")]
    nav = lead + pages
    n = numbers(fam)
    if S["history"]:
        if ("changes.html", "Changes") not in MADE:
            MADE.append(("changes.html", "Changes"))
        write_history(fam, n)
    readme = fill((ROOT / "README.md").read_text(encoding="utf-8"), n)
    front = render(readme)
    contents = front
    if S["universe"]:
        front = map_front(fam, n, front)
    if S["history"]:
        at = front.find("</p>", front.find("</h1>"))
        at = len(front) if S["universe"] else (at + 4 if at >= 0 else 0)   # the map's front page: after the numbers
        front = front[:at] + '<section id="watched" hidden></section>' + WATCH_JS % {"store": S["storage"]} + front[at:]
    if S["universe"]:
        import universe
        data = universe.make(fam, lambda r: (r["pyproject"] or {}).get("kind") or "app / tool", PANEL)
        (SITE / "universe.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # following a sentence through OpenVoiceOS on the map (loaded only when someone does)
        sim, per_lang = universe.simulation(fam, data, lambda m: f"bus-{slug(namespace(m))}.html#{slug(m)}" if m in fam.msgs else None)
        (SITE / "sim.json").write_text(json.dumps(sim, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        for code, x in per_lang.items():       # each language's skills, fetched when it is picked
            (SITE / f"sim-{code}.json").write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        at = front.find("</p>", front.find("</h1>"))
        at = len(front) if S["universe"] else (at + 4 if at >= 0 else 0)   # the map's front page: after the numbers
        front = front[:at] + universe.html(data, sim["langs"]) + front[at:]
    write("index.html", page(S["index"], front, "index.html", nav,
                             fam.made, None, nav[1] if len(nav) > 1 else None))
    if S["universe"]:
        write("contents.html", page("Contents", contents, "contents.html", nav, fam.made, nav[0],
                                    pages[0] if pages else None))
    for i, (path, name, title) in enumerate(pages):
        nxt = pages[i + 1] if i + 1 < len(pages) else (None, MADE[0][0], MADE[0][1])
        write(name, page(title, render(fill(path.read_text(encoding="utf-8"), n)), name, nav, fam.made,
                         nav[i + len(lead) - 1], nxt))

    # the repos' own documents (SPEC.md, docs/…): pages here, opened in a window from a component's page
    for name, r in fam.repos.items():
        for f in r.get("specs") or []:
            body = doc_html(r, f)
            if body is not None:
                DOCS[(name, f)] = body
    for (name, f), body in DOCS.items():
        r = fam.repos[name]
        head = (f'<p class="meta"><a href="c-{esc(name)}.html">{esc(name)}</a> · <code class="docname">{esc(f)}</code> · '
                f'<a class="docgh" href="{esc(gh_link(r, f))}">Open on GitHub ↗</a></p>')
        write(doc_page(r, f), page(f"{name} · {f}", head + f'<div class="mddoc">{body}</div>', "components.html",
                                   nav, fam.made))
    write("components.html", page("Components", components_page(fam), "components.html", nav, fam.made))
    for name, r in fam.repos.items():
        write(f"c-{name}.html", page(name, component_page(fam, r), "components.html", nav, fam.made))
    body, spaces = bus_page(fam)
    write("bus.html", page("Bus messages", body, "bus.html", nav, fam.made))
    for space, msgs in spaces.items():
        write(f"bus-{slug(space)}.html", page(space, namespace_page(fam, space, msgs), "bus.html", nav, fam.made))
    write("settings.html", page("Settings and configuration", settings_page(fam), "settings.html", nav, fam.made))
    write("health.html", page("Health", health_page(fam), "health.html", nav, fam.made))
    write("ecosystem.html", page("The ecosystem", ecosystem_page(fam), "ecosystem.html", nav, fam.made))
    if S.get("api"):
        write_api(fam)
    if S["history"]:
        write("changes.html", page("Changes", changes_page(fam), "changes.html", nav, fam.made))
    write("search.html", page("Search", search_page(), "search.html", nav, fam.made))
    (SITE / "family.json").write_text(json.dumps(peek_data(fam), ensure_ascii=False, separators=(",", ":"), default=str),
                                    encoding="utf-8")
    # owner/repo (lower case) -> its page: how OVOS Klondike Mercantile links a repo here
    (SITE / "repos.json").write_text(json.dumps({r["full"].lower(): f"c-{name}.html" for name, r in sorted(fam.repos.items())},
                                                separators=(",", ":")), encoding="utf-8")
    (SITE / "search.json").write_text(json.dumps(search_index(fam, pages), ensure_ascii=False, separators=(",", ":")),
                                      encoding="utf-8")

    # every local link and picture must exist
    missing = []
    for f in SITE.glob("*.html"):
        for ref in re.findall(r'(?:href|src)="([^"#:]+)(?:#[^"]*)?"', f.read_text(encoding="utf-8")):
            if not ref.startswith(("../", "//")) and not (SITE / ref).exists():
                missing.append(f"{f.name}: {ref}")
    if missing:
        print("Missing:\n  " + "\n  ".join(sorted(set(missing))[:40]))
        sys.exit(1)
    print(f"Built {len(pages) + 1} written pages, {len(fam.repos)} components and {len(spaces)} namespaces in {SITE}")


def write(name, text):
    (SITE / name).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
