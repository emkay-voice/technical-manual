# 1. How this manual works

## Two kinds of pages

**Written** – these chapters. They describe the architecture: what runs
where, how the parts connect, the flows that cross several repos, and why it
is built that way. They change when the design changes, not with every commit.

**Made from the code** – Components, Bus messages, Settings and
configuration, Health. They are made every night by reading every repo of
[emkay-voice](https://github.com/emkay-voice) (and the few outside it that
Emkay uses, listed in [`sources.yaml`](https://github.com/emkay-voice/technical-manual/blob/main/sources.yaml)). Nothing there is
typed by hand except what each repo says about itself in its own files:

| What | Read from |
|---|---|
| package, version, licence, dependencies | `pyproject.toml` |
| the kind of part (skill, PHAL plugin, …) | the entry points in `pyproject.toml` |
| bus messages sent and heard | the Python code (its syntax tree) and Emkay's JavaScript |
| what each message is for, its data | the repo's own [`docs/bus.yaml`](10-bus-yaml.md) |
| settings a user can change | `controlpanel.json` (with its English texts), `settingsmeta.json` |
| settings read without a field | `self.settings.get(…)` / `self.settings[…]` in the code |
| intents, vocabularies, dialogs, languages | `locale/` |
| where its texts are translated | [OVOS Localize](https://openvoiceos.github.io/ovos-localize/)'s own list of the repos it translates – a component there links to its page |
| contracts | `SPEC.md`, `LENDING.md`, `docs/*.md` |
| configuration shipped | `mycroft.conf` files in the repo |

Each made page says when it was made and links every message to the line of
code it was found in, at the commit that was read. Hold the mouse over such a link and
the lines around it show, as in an editor – read from that commit, when you ask.

The same works for more: a bus message's name anywhere (what it does, who sends and hears it, its
data), a component (what it is, its version, messages and languages), a setting (its label, hint,
default and choices), a package (the newest version on PyPI), a commit (its message and date), and on
the Health page whether a repo has an open issue. The last two ask GitHub, which lets a browser that
isn't logged in ask 60 times an hour; when that's used up the window says so, and the links still
work. **⇔ Wide view** at the top of the menu gives the wide tables and diagrams the whole window.

The search box at the top of the menu finds a message, a repo, a setting or a
word in every page, and groups what it finds by where it is.

## What the code can't say

A message whose name is built while the code runs (`f"ovos.peers.{kind}"`,
a name passed in from elsewhere) can't be read from the code. The scanner
follows constants, lists, loops and comprehensions of names, what a method
returns (`{**self._kiosk_handlers(), …}`), `match`/`case` on a message's
type, and f-strings it can work out
(an unknown part is shown as `{…}`); what is left is listed on the
component's page under *Names made while running* – and the repo's
`docs/bus.yaml` names them. The [Health](https://emkay.ai/technical-manual/health.html) page shows where
the code and `docs/bus.yaml` don't agree.

## OpenVoiceOS' part and Emkay's

Emkay is OpenVoiceOS, not a fork: the bus, ovos-core, the pipeline, the
plugin manager, skills, ovos-gui and ovos-audio are OVOS' own. This manual
describes only what Emkay adds or does differently, and links the rest:

- [The OVOS technical manual](https://openvoiceos.github.io/ovos-technical-manual/) – the architecture,
  the [bus](https://openvoiceos.github.io/ovos-technical-manual/100-bus_service/),
  [PHAL](https://openvoiceos.github.io/ovos-technical-manual/340-PHAL/),
  [configuration](https://openvoiceos.github.io/ovos-technical-manual/110-config/),
  [pipelines](https://openvoiceos.github.io/ovos-technical-manual/pipelines_overview/)
- [The OVOS message spec](https://openvoiceos.github.io/message_spec/) – OVOS' own bus messages
- [OpenVoiceOS/architecture](https://github.com/OpenVoiceOS/architecture) – the GUI-1 and face specs Emkay's screens follow

On the made pages, OVOS' own messages are shown in grey and link to the
message spec; only who in the Emkay family uses them is listed.

## Words

| Word | Means here |
|---|---|
| **the bus** | OpenVoiceOS' messagebus. In Emkay an in-process bus (FakeBus), on a device a websocket |
| **message** | a bus message: a type (`ovos.home.set`), data (a dict) and a context |
| **sends / hears** | emits / listens to a message |
| **the family** | everything in emkay-voice, plus the repos in `sources.yaml` |
| **a device** | anything that runs Emkay: a phone, tablet, PC browser, TV – or a Mark II / Pi with the image |
| **the house** | Emkay Home: the OpenVoiceOS in the house |
| **the page** | the browser tab Emkay runs in, as opposed to its workers |
