# 5. Emkays together

<img src="../images/diagrams/together.svg" alt="My Emkay, sharing with the house, and Emkay Home thinking" width="760">

An Emkay can work with other devices in four ways. They are different
mechanisms that can be combined, and they are chosen in *Where should Emkay
think?* in Emkay's menu.

| | Satellite (HiveMind) | Sharing with the house (peers) | My Emkay (sync) | Home Assistant |
|---|---|---|---|---|
| Who thinks | the house | each Emkay | each Emkay | each Emkay, or HA Assist as the brain |
| What crosses | everything said, as utterances | only borrowed requests and events, never audio or utterances | settings, data, events, installed skills | Assist pipeline / HA's API |
| Transport | wss to hivemind-core (Noise) | WebRTC on the LAN, no STUN, no relay | a private GitHub repo, sealed files | HA's websocket API |
| Network | the LAN (or wherever the house is reachable) | the LAN only | any network | where HA is reachable |
| Repo | [emkay](https://github.com/emkay-voice/emkay) (`web/brains/hivemind*.js`), [emkay-home](https://github.com/emkay-voice/emkay-home) | [ovos-PHAL-plugin-peers](https://emkay.ai/technical-manual/c-ovos-PHAL-plugin-peers.html) | [ovos-PHAL-plugin-sync](https://emkay.ai/technical-manual/c-ovos-PHAL-plugin-sync.html), [my](https://github.com/emkay-voice/my) | [ovos-phal-plugin-ha-link](https://emkay.ai/technical-manual/c-ovos-phal-plugin-ha-link.html), [andlo/ha-ovos-integration](https://github.com/andlo/ha-ovos-integration) |
| Contract | HiveMind's | [SPEC.md](https://github.com/emkay-voice/ovos-PHAL-plugin-peers/blob/main/SPEC.md), [LENDING.md](https://github.com/emkay-voice/ovos-PHAL-plugin-peers/blob/main/docs/LENDING.md) | [DESIGN.md](https://github.com/emkay-voice/ovos-PHAL-plugin-sync/blob/main/docs/DESIGN.md) | – |

## Brains

The page chooses where an utterance goes (`web/brains/`):

| Brain | File | Utterances go to |
|---|---|---|
| local | `local.js` | the OVOS worker on this device (the default) |
| HiveMind | `hivemind-brain.js`, `hivemind.js` | the house's hivemind-core. The device keeps the face, wake word, microphone, speaker and its own speech, unless the house does speech |
| Home Assistant | `homeassistant-brain.js` | HA's Assist pipeline. Emkay registers in HA like an Assist device |

`brain.js` is the shared part; `choose.js` and `saved.js` are the menu and
the remembered choice. A satellite still has its own control panel and
menus; the house's panel opens the same way as Emkay's own.

## Sharing with the house (peers)

Each device keeps its own brain and borrows from the others what it can't do
itself (a browser can't reach the home's hubs, a phone can't run a large
model). The model, from [SPEC.md](https://github.com/emkay-voice/ovos-PHAL-plugin-peers/blob/main/SPEC.md):

- An **offer** is a namespace a device lets others use: `requests` grouped
  as `read` / `control` / `admin` (admin is never offered by default), and
  `events` passed on to borrowers.
- A device **borrows** an offer by itself when another device has it and it
  doesn't. There is one lender per namespace, and the user can choose which.
  An offer can also be used **alongside** what the device has itself (the
  calendar and lists).
- **Addressed** offers (`addressed: true`, e.g. `ovos.intercom`) are sent to
  a named device, a room or `"all"` (`context.peers_to`). The end of a send is
  `ovos.peers.sent` `{id, delivered, unreachable, refused}`.
- **Forwarding:** a skill sends `ovos.home.set` as always. Peers takes it to
  the lender, which puts it on its own bus with the original context plus
  `context.peers = {from, request}` and `site_id` kept, and the answer
  (`message.response()`) comes back by `context.peers.request`. A message
  with `context.peers.from` is never forwarded again.
- **Unreachable:** peers answers for the lender with
  `{"ok": false, "error": {"code": "peer_unavailable" | "peer_timeout" | "not_allowed"}}`.
- `ovos.peers.*` is the device's own and is never forwarded.

What is lent today is in [LENDING.md](https://github.com/emkay-voice/ovos-PHAL-plugin-peers/blob/main/docs/LENDING.md):

| Offer | What |
|---|---|
| `ovos.home` | the home (lights, heat, scenes, events) |
| `ovos.calendar`, lists | the house's calendar, lists and schedules |
| media | the house's music, the new OCP way: MediaProviders on both sides ([ovos-media-provider-peer](https://emkay.ai/technical-manual/c-ovos-media-provider-peer.html), [ovos-PHAL-plugin-media-lender](https://emkay.ai/technical-manual/c-ovos-PHAL-plugin-media-lender.html)) |
| `ovos.persona` | the house's assistant ([ovos-peer-persona-plugin](https://emkay.ai/technical-manual/c-ovos-peer-persona-plugin.html)) |
| `ovos.intercom` | messages between the devices (addressed) |

In Emkay a Web Worker has no `RTCPeerConnection`, so the page holds the
connections (`web/peers.js`) and `py/emkay_mobile/peers_link.py` is peers'
connector, talking to them with `"peers"` posts. Devices find each other
through sealed files in a storage. For the house that storage is the house
itself (`/peers-store/`, [chapter 4](04-emkay-home.md)).

## My Emkay (sync)

My Emkay makes several Emkays one assistant without a server: the work PC,
the living room and the bedroom. The devices are **synced, not connected**.
Each one writes sealed files to a storage they share (in Emkay a private
GitHub repo, with a token the user makes) and reads the others'. What is
shared: events, values, skills' settings, language/location/units, and
installing or removing skills on chosen devices. Devices differ, so mostly
data and settings travel. The page at [my.emkay.ai](https://my.emkay.ai) is
static: it lists the group's devices and their control panels, with no
central server. Generic PHAL plugins don't know about My Emkay: parts backed
by sync go in their own plugins (e.g. `ovos-calendar-plugin-sync`).

## Home Assistant

- **As the brain:** HA's Assist pipeline answers, and Emkay keeps its face.
- **The HA link** ([ovos-phal-plugin-ha-link](https://emkay.ai/technical-manual/c-ovos-phal-plugin-ha-link.html)
  with [andlo/ha-ovos-integration](https://github.com/andlo/ha-ovos-integration)):
  any OVOS appears in HA as a device, with its control-panel settings as
  entities and its network log, so HA automations can e.g. turn listening
  off at night. There is one HA connection with one login, tied to *Where
  should Emkay think?*.
- **As a home brand** ([ovos-home-plugin-homeassistant](https://emkay.ai/technical-manual/c-ovos-home-plugin-homeassistant.html)):
  HA is one more hub behind the home contract, mirroring exactly the
  entities HA exposes to voice assistants ([chapter 6](06-the-home.md)).

The HA link and sharing the house's home shouldn't both be on.
