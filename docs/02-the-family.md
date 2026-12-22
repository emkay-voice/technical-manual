# 2. The family

<img src="../images/diagrams/family.svg" alt="Emkay, Emkay Home, My Emkay, the store, Emkay Dev, kiosk and capsule, and emkay-voice's skills and plugins – all built on OpenVoiceOS" width="760">

Every part, the repo it lives in, and where it runs. The full list of repos,
with each one's details, is [Components](https://emkay.ai/technical-manual/components.html).

## The parts

| Part | Repo | Runs | Address |
|---|---|---|---|
| **Emkay** – OpenVoiceOS in a browser | [emkay](https://github.com/emkay-voice/emkay) | the browser of a device | app.emkay.ai |
| Emkay's screen (GUI-1 client, face packs) | [ovos-gui-web](https://github.com/emkay-voice/ovos-gui-web) | in Emkay's page; any OVOS | – |
| Emkay on a Mark II or Pi | [emkay-bootable](https://github.com/emkay-voice/emkay-bootable) | an image on the device | – |
| Emkay Home on a PC or a Pi | [emkay-home-bootable](https://github.com/emkay-voice/emkay-home-bootable) | an image on the machine | `emkay-home.local` |
| Kiosk guides and helper scripts | [emkay-kiosk](https://github.com/emkay-voice/emkay-kiosk) | the device | emkay.ai/kiosk |
| **Emkay Home** – the house's OpenVoiceOS | [emkay-home](https://github.com/emkay-voice/emkay-home) | Docker on a machine in the house; HA app | `https://<house>/` |
| **My Emkay** – your Emkays as one | [my](https://github.com/emkay-voice/my), [ovos-PHAL-plugin-sync](https://github.com/emkay-voice/ovos-PHAL-plugin-sync) | each Emkay; a private GitHub repo as storage | my.emkay.ai |
| Sharing with the house | [ovos-PHAL-plugin-peers](https://github.com/emkay-voice/ovos-PHAL-plugin-peers) | each Emkay and the house | – |
| **The store** | [store](https://github.com/emkay-voice/store), fed by [emkay-voice/klondike](https://github.com/emkay-voice/klondike) | GitHub Pages; nightly tests in Actions | store.emkay.ai |
| **Emkay Dev** | [dev](https://github.com/emkay-voice/dev) | – | dev.emkay.ai |
| Emkay Blocks | [blocks](https://github.com/emkay-voice/blocks) | the browser | blocks.emkay.ai |
| Emkay Code (VS Code extension) | [code](https://github.com/emkay-voice/code) | vscode.dev / VS Code | code.emkay.ai |
| Emkay Terminal | [terminal](https://github.com/emkay-voice/terminal) | inside Emkay | – |
| The design guide, icons, audit | [design](https://github.com/emkay-voice/design) | – | – |
| The manual / this manual | [manual](https://github.com/emkay-voice/manual), [technical-manual](https://github.com/emkay-voice/technical-manual) | GitHub Pages | emkay.ai/manual, emkay.ai/technical-manual |
| Skills and plugins | `ovos-skill-…`, `ovos-…-plugin-…` | any OpenVoiceOS | – |

## Kinds of repos

Most repos are a plain OpenVoiceOS skill or plugin with OVOS' own name, one
per repo, that any OVOS can use; the README says when it was made for Emkay.
The kind on a component page comes from the entry points in `pyproject.toml`:

| Kind | Entry point group | Loaded by |
|---|---|---|
| skill | `opm.skill` / `ovos.plugin.skill` | ovos-core's SkillManager |
| pipeline plugin | `opm.pipeline` | ovos-core's IntentService (`intents.pipeline`) |
| PHAL plugin | `opm.phal` | the PHAL service (in Emkay: `worker_main.py`, `phal_extra.py`) |
| audio transformer | `opm.transformer.audio` | the listener (`listener.audio_transformers`) |
| TTS / STT plugin | `opm.tts` / `opm.stt` | ovos-audio / the listener (`tts.module`, `stt.module`) |
| media plugin | `opm.media.*`, `opm.ocp.*` | ovos-media / OCP |
| persona, solver | `opm.persona`, `opm.solver.*` | ovos-persona |
| home brand | `opm.home` | [ovos-PHAL-plugin-home](https://emkay.ai/technical-manual/c-ovos-PHAL-plugin-home.html) |
| calendar source | `ovos.calendar.source` | [ovos-PHAL-plugin-calendar](https://emkay.ai/technical-manual/c-ovos-PHAL-plugin-calendar.html) |
| adventure | `ovos.adventure` | [ovos-skill-adventure](https://emkay.ai/technical-manual/c-ovos-skill-adventure.html) |
| teacher data | `ovos.teacher.data` | [ovos-teacher-core](https://emkay.ai/technical-manual/c-ovos-teacher-core.html) |

The exact group names each repo uses are on its component page.

## How a repo is kept

The rules are in [emkay-voice/design](https://github.com/emkay-voice/design)
(`guide/`), checked every day by its audit: name, topics, Apache-2.0,
`main` as default branch, an icon in README, pyproject and `skill.json`,
golden utterances for every language a skill speaks, OVOS Localize for
translations, and [`docs/bus.yaml`](10-bus-yaml.md) for every repo that uses
the bus.

## Outside emkay-voice

Only what Emkay actually uses:

| Repo | Why |
|---|---|
| [andlo/ovos-common-reading-pipeline-plugin](https://github.com/andlo/ovos-common-reading-pipeline-plugin) | common reading – a dependency of Emkay and Emkay Home (read into this manual) |
| [andlo/haos-ovos-addons](https://github.com/andlo/haos-ovos-addons) | the Home Assistant add-ons Emkay Home's HA app builds on |
| [emkay-voice/klondike](https://github.com/emkay-voice/klondike) | the GitHub-wide OVOS skill directory that feeds the store |
| [andlo/ha-ovos-integration](https://github.com/andlo/ha-ovos-integration) | the Home Assistant side of Emkay's HA link (an OVOS as a device in HA) |

Everything else is OpenVoiceOS' own, installed from PyPI at the versions in
Emkay's [`requirements/`](https://github.com/emkay-voice/emkay/tree/main/requirements)
and Emkay Home's [`image/requirements.txt`](https://github.com/emkay-voice/emkay-home/blob/main/image/requirements.txt).
