# 8. Emkay Dev

Emkay Dev ([dev](https://github.com/emkay-voice/dev), dev.emkay.ai) is the
umbrella over the ways to make skills, all in the browser:

| Part | Repo | Where | What |
|---|---|---|---|
| **Emkay Blocks** | [blocks](https://github.com/emkay-voice/blocks) | blocks.emkay.ai, or from the house at `/blocks/` | Scratch-style blocks that generate Python, with Emkay running beside them; one file per block, texts in `locale/` |
| **Emkay Code** | [code](https://github.com/emkay-voice/code) (extension `emkay-voice.emkay-code`) | code.emkay.ai → vscode.dev with the extension | a skill's files in VS Code, run in an Emkay beside the editor (`?dev`) |
| **Emkay Terminal** | [terminal](https://github.com/emkay-voice/terminal) | inside Emkay, off until turned on | a shell into the Emkay that's running |
| **The store** | [store](https://github.com/emkay-voice/store) | store.emkay.ai | the skills that work, tested every night |
| **Examples** | `ovos-skill-<name>-example` | – | one repo per Blocks example, kept in step by Blocks' CI, also Code templates |

## Emkay as a development host

With `?dev`, Emkay takes a skill from the window it sits in as files, not as
a package, and reloads it a moment after a save (`py/emkay_mobile/dev.py`,
`web/dev.js`). Three helpers use the Python environment that Emkay already
has:

| Module | For |
|---|---|
| `code_help.py` | Jedi answers the editor's completion and "go to definition" against the exact versions the skill runs with |
| `debugger.py` | breakpoints, variables and stepping in a skill, from Emkay Code's debugger |
| `translate.py` | *Add language*: a skill's `en-US` files machine-translated in the browser with OVOS Localize's own rules (slots masked, lines that don't come back intact are dropped) |

`github.py` installs a skill straight from a GitHub repository
(`git+https://github.com/owner/repo@ref`): it asks GitHub's API for the
commit and files and builds the wheel in the browser.

## Helpers for skill makers

Two packages for any OpenVoiceOS, not only Emkay:

| Package | What |
|---|---|
| [ovos-bus-names](https://emkay.ai/technical-manual/c-ovos-bus-names.html) | hear a bus message under its Mycroft-era name and its `ovos.*` name, and run once. Until OVOS' stable channel has ovos-bus-client 2.x's bridge, Emkay's repos hear both names and send the old one; this does the hearing and the de-duplication (Python, and a JS copy for raw-websocket clients) |
| [ovos-prospector](https://emkay.ai/technical-manual/c-ovos-prospector.html) | the [atlas](https://emkay.ai/atlas/)' and [Klondike](https://emkay.ai/klondike/)'s data as answers – `search`, `repo`, `message`, `impact`, `changes`, `channels`, `follow`, `installed` – as an MCP server or from Python; [ovos-skill-prospector](https://emkay.ai/technical-manual/c-ovos-skill-prospector.html) asks the same by voice |

## Where a finished skill goes

- **In Emkay**, installed like any other.
- **To the house**: 🏠 *To the house* in Blocks served from the house. The
  house keeps it in its config volume with a line in `skills.list`
  ([chapter 4](04-emkay-home.md)).
- **To a chosen Emkay** in My Emkay.

No one publishes to the store. A skill gets into the store when it is
released on GitHub and PyPI, found by
[Klondike](https://github.com/emkay-voice/klondike), and passes
the nightly tests: it loads, its golden utterances reach it, and, for
providers and plugins without examples, it makes no network calls a browser
refuses. Skills are also tested on a real OVOS (as Emkay Home runs them),
so a skill that only works on Emkay Home is shown as such.

## The store's data

The store marks each skill as being for Emkay, for Emkay Home, or for both.
It also marks concept repos (topic `concept`, left out), alphas, and skills
that are *not reviewed yet* (`data/categories.json`), following the design
guide's rules ([chapter 9](09-build-test-release.md)).
