# 6. The home

Repo: [ovos-PHAL-plugin-home](https://emkay.ai/technical-manual/c-ovos-PHAL-plugin-home.html) –
the contract is its [SPEC.md](https://github.com/emkay-voice/ovos-PHAL-plugin-home/blob/main/SPEC.md),
and this chapter is the map.

Simple home control by voice, all in the house: lights, heat, blinds,
sensors, scenes and events. It sits behind one contract on the OVOS bus, with
one PHAL plugin per hub (a *brand*). It is deliberately not a new Home
Assistant: locks, energy history and media players are out, and advanced
users have HA, which is one more brand here.

```
 skill (ovos-skill-home) ─┐                       ┌─ ovos-home-plugin-demo
 Emkay Blocks' home blocks ┼─ bus: ovos.home.* ──► ovos-PHAL-plugin-home ─┼─ ovos-home-plugin-dirigera, -hue, -shelly
 control panel page ───────┘   (the contract)      (the manager)          ├─ ovos-home-plugin-homeassistant
 peers (lent to Emkays) ───┘                                              └─ … openhab, homey, hubitat, zigbee2mqtt, ihc
```

## The model

- **Ids:** `<brand>:<hub>:<the brand's own id>`. They stay the same across
  restarts.
- **Rooms:** rooms with the same name from different brands are merged into
  one automatically.
- **Devices:** a device has capabilities (`on`, `brightness`, `color`,
  `temperature`, `position`, …), state, and units.
- **Scenes:** from the brands.
- **Sites:** which room an OVOS device or satellite stands in (`site_id`),
  so "turn off the light" means that room.

## The bus contract

| Group | Messages |
|---|---|
| **read** | `ovos.home.get`, `ovos.home.find` (what the user means, with `candidates` for "which one?"), `ovos.home.device.get`, `ovos.home.room.get`, `ovos.home.site.get` |
| **control** | `ovos.home.set` (absolute or relative changes, checked against each capability), `ovos.home.scene.activate` |
| **changes** | `ovos.home.changed`, `ovos.home.updated` |
| **events** | `ovos.home.event`: `contact.*`, `motion.*`, `leak.*`, `smoke.*` (alarm), `button.pressed`, `battery.low`, `device.(un)available` – with a severity. Alarms are said on every device, and other announcements can be switched off per device |
| **admin** (control panel only) | `ovos.home.brands.get`, `ovos.home.brand.discover`, `ovos.home.brand.pair` (→ `ovos.home.brand.pair.status`), `ovos.home.brand.unpair`, `ovos.home.room.update`, `ovos.home.device.update`, `ovos.home.site.update`, `ovos.home.announce.update`, and the panel page's `ovos.home.panel.*` |

Every request is answered with `<type>.response`, shaped
`{"ok": …, "error": {"code", "message"}}` on failure. The groups are what
peers lends ([chapter 5](05-together.md)) and what a HiveMind satellite may
send. Each message, with its data and who uses it, is on
[ovos.home](https://emkay.ai/technical-manual/bus-ovos-home.html).

## Brands

- **Packaging:** one repo and package per brand, `ovos-home-plugin-<brand>`,
  found through the entry point group `opm.home`. Each is built on an
  existing library for its protocol (`dirigera`, `aiohue`, `aioshelly`, …).
- **The class:** `HomeBrand` (from `ovos_phal_plugin_home`), with
  `start`/`stop`, pairing (`discover`, `pair(hub, progress)`, `unpair`),
  `get_home() -> BrandHome`, `set(changes)` (absolute values only, already
  checked by the manager) and `activate_scene`.
- **Config and secrets:** the manager runs one asyncio loop, and a
  synchronous library runs in an executor. Keys are kept in `BrandStorage`.
  A brand says whether it needs the internet.

The brands are listed under *home brand plugin* on
[Components](https://emkay.ai/technical-manual/components.html#home-brand-plugin).
The brand logos are the brands' own.

## In Emkay and Emkay Home

- **Emkay Home** runs the manager and the brands and lends `ovos.home` with
  peers.
- **An Emkay** (a browser can't reach hubs) borrows it. `ovos-skill-home` is
  a default skill in every Emkay, and it works the same whether the home is
  local or borrowed.
- **Blocks** reach the house's home through Emkay Home's `/api/home/bus`,
  which only allows what a skill asks, and `/api/home/events`
  ([chapter 4](04-emkay-home.md)).
