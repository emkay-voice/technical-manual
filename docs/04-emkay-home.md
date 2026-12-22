# 4. Emkay Home

Repo: [emkay-voice/emkay-home](https://github.com/emkay-voice/emkay-home) – its
README is the full description, and this chapter is the technical summary.
The made page: [emkay-home](https://emkay.ai/technical-manual/c-emkay-home.html).

Emkay Home is stock OpenVoiceOS for the house (ovos-docker's images), plus
hivemind-core, a page (`emkay_home/`) and a profile. It is not a fork. It is
optional: every Emkay runs on its own.

## Services

`compose/docker-compose.yml`, host network:

| Service | Image | Does |
|---|---|---|
| `ovos_messagebus`, `ovos_core` | `smartgic/ovos-*:alpha` (ovos-docker); `ovos_core` with the house's skills put in, `core/` | stock OVOS, the "server" compose: no microphone or speaker in the house |
| `emkay_home` | `image/` | hivemind-core 5 (Noise) and the house page, `emkay_home/` |
| `emkay_home_panel` | `panel/` | the stock ovos-control-panel for the house's OVOS, on localhost |
| `emkay_home_stt`, `emkay_home_tts` | `speech/` | `ovos-stt-server` (onnx-asr, a model per language) and `ovos-tts-server` (Piper), when speech is in the house |
| `emkay_home_restarter` | `docker:cli` | restarts `ovos_core` / the speech servers when the page asks; the only one with the Docker socket, and no network |
| `emkay_home_ollama` | `ollama/ollama` (`compose/assistant.yml`, optional) | the house's assistant's model, on localhost |
| `caddy` | `caddy:2` | one https address with the house's own CA (`caddy/Caddyfile`) |

## Addresses (Caddy)

| Path | Goes to |
|---|---|
| `/` | the house page (`emkay_home`) |
| `/hivemind` | hivemind-core (websocket, Noise) |
| `/emkay/` | Emkay itself, served from the house (the `site` release) |
| `/blocks/` | Emkay Blocks, served from the house |
| `/peers-store/` | the house's peers meeting place (a small part of WebDAV, `app.PeersStore`) |
| `/speech/stt/`, `/speech/tts/` | the speech servers – for a paired Emkay only (its HiveMind key as Bearer) |
| `/api/home`, `/api/home/bus`, `/api/home/events` | the home for Blocks: names, a few allowed bus calls, server-sent events (`ovos.home.event`, `ovos.home.changed`) |
| `/api/house-info` | what a paired Emkay may ask about the house (speech, …) |
| `:8500/` | the control panel, behind the house page's sign-in (`forward_auth`; Caddy adds the panel's token) |

## Configuration

`emkay_home/profile/` is seeded into the OVOS config on the first start:

- `skills.list` – made by `tools/sync_profile.py` from the same
  `requirements/` app.emkay.ai is built from, so the house and the browser
  stay alike; plus `ovos-network-log`
- `mycroft.conf` – ovos-installer's intent pipeline, *about Emkay* in place
  of ovos-skill-personal

After that they are the house's to change. The panel has its own system
layer, `panel/system.conf` (Emkay's look, no ovos-audio, the house's setup
guide). The house writes OVOS' location from the time zone the browser sends
the first time the page is opened (`house.set_location`).

The house's own skills (made in Blocks, uploaded, or from GitHub) live in
the OVOS config volume (`emkay-skills/<package>/<revision>/`) with a line in
`skills.list`; a removed one goes on OVOS' blacklist (`emkay_home/skills.py`).

## Pairing an Emkay

1. The house page (https, signed in) makes a one-time code, valid for ten
   minutes, shown as a QR code: `http://<house>/#t=<code>`. Never mailed.
2. The device opens the welcome page over plain http. The code is in the
   fragment, which a browser never sends.
3. The welcome page checks whether the device trusts the house's CA. If it
   doesn't, it offers the certificate with a guide. If it does, it goes on to
   `https://<house>/pair#t=<code>`.
4. The pair page asks **where Emkay should think**:
   - **On the device**: the code is traded for the house's peers code. Emkay
     opens with `#house=<code>&name=<name>` and joins the house with
     [peers](05-together.md#sharing-with-the-house-peers) over WebRTC on the
     LAN.
   - **In the house**: the code is traded for a new hivemind-core client.
     Emkay opens from `https://<house>/emkay/` with
     `#hivemind=<base64 JSON>`: host, port 443, path `/hivemind`, key,
     password, language, and the Noise PSK (`psk`, `pskNode`). The house
     derives the PSK with argon2id once, so a phone doesn't have to.

A satellite may send only what it is given (`hive.ALLOWED`, the
defaults hivemind-core 4 had). The house's node id is kept in its own volume
(`hivemind_identity`). Emkays remember the key they met first.

## Certificates

The default is the house's own CA (`tls internal` in Caddy). The other
options are a certificate the house already has, or your own domain with
your own DNS token. Nothing is issued from emkay.ai.
[`docs/certificates.md`](https://github.com/emkay-voice/emkay-home/blob/main/docs/certificates.md)
has the details.

## Speech in the house

*Speech* on the house page: **on the devices** (each Emkay in its browser)
or **in the house**. The house suggests one from its cores and memory. In
the house, OVOS' own servers do the work, with their own config, so the
house's OVOS is left alone. For Danish the model is NVIDIA's Danish Parakeet
([`docs/danish-speech.md`](https://github.com/emkay-voice/emkay-home/blob/main/docs/danish-speech.md)).
The pairing link tells a new Emkay about it. One paired earlier asks
`/api/house-info`.

## The house's assistant

Off by default. When turned on (*Settings → The house's assistant*), with
Ollama in the house or any OpenAI-compatible server on the LAN, the house:

- writes a persona (`ovos-chat-openai-plugin`) into ovos_core's personas
- installs `ovos-openai-plugin`
- makes ovos-persona ignore personas from plugins
- lends `ovos.persona` with peers
- restarts ovos_core

An Emkay asks it only when nothing on the Emkay matched and *Ask the house's
assistant* is on, through
[ovos-peer-persona-plugin](https://emkay.ai/technical-manual/c-ovos-peer-persona-plugin.html).
Turning it off takes all of this back.

## Guardian for the house

`ovos_core` and `emkay_home` both run
[ovos-network-log](https://emkay.ai/technical-manual/c-ovos-network-log.html).
The house keeps a week of it in `DATA/network.jsonl`, in Emkay's format:
host, amount, who asked and the service, never a path, query or body. The
house page shows today by host and marks hosts that are new this week.

## Ways in

The one-line installer (`install/home.sh`, served as `emkay.ai/home.sh`)
works on Debian, Ubuntu, Raspberry Pi OS, Fedora, RHEL, Mint, Arch,
openSUSE and Alpine, including LXC with nesting. It puts the setup in
`/opt/emkay-home` and installs `emkay-home` (status, update, logs, restart,
uninstall). The other ways in are by hand with Docker compose, the Home
Assistant app (`ha-addon/`, built on
[andlo/haos-ovos-addons](https://github.com/andlo/haos-ovos-addons)), and
the others presented as equals at [emkay.ai/home](https://emkay.ai/home/).
