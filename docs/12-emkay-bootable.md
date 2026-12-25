# 12. emkay-bootable: one image, three places to think

[emkay-bootable](https://github.com/emkay-voice/emkay-bootable) makes one image
for the Mycroft Mark II and the Raspberry Pi 4/5. Chapter 11 is about its disk
and its updates. This chapter covers what runs on it: where Emkay thinks, what the device is, how
it shows up in Home Assistant, and the screen.

## Two choices

| File (`~/.config/emkay/`) | Values | Until chosen |
|---|---|---|
| `mode` – where Emkay thinks | `self`, `house`, `ha` (and `setup`: not chosen yet) | `setup`: the start guide on the screen |
| `form` – what the device is when the house or Home Assistant thinks | `display`, `speaker` | `display` with the house, `speaker` with Home Assistant |

`emkay-house` is the one place that reads them, in the shell and in Python
(`/usr/local/lib/emkay/house.py`):

```
emkay-house mode            # self | house | ha | setup
emkay-house form            # display | speaker
emkay-house is assist       # ha + speaker: the only state that runs LVA
emkay-house runs-core       # self, or house/ha as a display: OpenVoiceOS' core runs here
emkay-house house|ha|self   # think somewhere else
emkay-house form display|speaker
```

Services ask it in `ExecCondition=` (`emkay-house is assist`, `is-not assist`,
`is ha`). `emkay-mode.path` watches both files and starts or stops the system's
units (`/usr/local/sbin/emkay-mode`), and `house.switch()` does the user's units.

| State | Runs | The brain |
|---|---|---|
| `self` | the whole OpenVoiceOS: core, listener, audio, PHAL, GUI | the device |
| `house` + display | a small ovos-core with the device's own skills | `HYBRID_PIPELINE`: the house over HiveMind (`emkay-house-pipeline`), right after stop |
| `house` + speaker | the bridge to the house; the house hears and speaks | the house |
| `ha` + display | a small ovos-core with the device's own skills | `HA_PIPELINE`: `ovos-assist-pipeline-plugin-brain`, last |
| `ha` + speaker (*Emkay Assist*) | [Linux Voice Assistant](https://github.com/OHF-Voice/linux-voice-assistant) (`lva.service`), no OpenVoiceOS | Home Assistant's own pipeline |

**A display** (`house.hybrid_conf(on, brain)`) writes only the keys it takes away
again into `~/.config/mycroft/mycroft.conf`: the pipeline, every installed skill
blacklisted except the device's own (`DEVICE_SKILLS`: the clock, Hygge, the house's
buttons …) and the ones you installed yourself (those with a `direct_url.json`), and
a marker (`emkay_hybrid`: the brain). With the house, the device's own
ovos-PHAL-plugin-home is turned off: the house's home answers. With Home
Assistant, Home Assistant becomes its brand (below).

**Home Assistant as the brain** goes through the Emkay device in Home Assistant:
`ovos-assist-pipeline-plugin-brain` sends `ovos.assist.process`, and
ovos-PHAL-plugin-esphome calls `conversation.process` – no token, only *Allow the
device to perform Home Assistant actions* on the ESPHome entry.

## The device in Home Assistant (ESPHome)

Every image is an ESPHome device, whatever it thinks with:
`emkay-esphome.service` runs `/usr/local/sbin/emkay-esphome`, which runs
[ovos-PHAL-plugin-esphome](https://github.com/emkay-voice/ovos-PHAL-plugin-esphome)
on its own (`python -m ovos_phal_plugin_esphome`, in `~/.venvs/esphome` – it
needs aioesphomeapi, which OpenVoiceOS' venv can't have).

- **Name:** `emkay-NNNN-emkay`, shown as *Emkay emkay-NNNN*; manufacturer Emkay,
  the model from the board (*Mycroft Mark II*, or the Pi's own model), the build
  as its version. The MAC is made from the machine id, so Home Assistant keeps
  knowing it after an update.
- **The device's own entities** (`/usr/local/lib/emkay/esphome_emkay.py`, as
  `--extras`): *Firmware* (an update: the newest image, *Install* runs
  `emkay-update apply`), *Brain*, *The device is*, *Face*, *Restart*,
  *Restart the device*, *Turn off*, the screen's light, and *The screen shows*
  for Emkay Assist. Their words are in 13 languages.
- **OpenVoiceOS' entities** (heard, said, state, volume, microphone, sleep,
  listen, stop, *Say*, *Ask*) come only while the core runs here: the wrapper
  passes `--no-bus` unless `emkay-house runs-core`.
- **Emkay Assist** is a second ESPHome device, LVA's own (port 6053): Home
  Assistant knows it as `lva-<mac>`, shown as *Emkay Assist emkay-NNNN*
  (`lva.service --name`, only the name shown).

## Home Assistant's login, and the house's buttons

Emkay Assist's page server (`/usr/share/emkay/assist/panel.py`, port 8089, the
device only) runs whenever Home Assistant thinks (`emkay-house is ha`). It
does Home Assistant's own OAuth login, as Home Assistant's apps do: `/ha` makes
the address to open on the phone, `/auth/callback` takes the code, and the
tokens are kept as Home Assistant's own page keeps them
(`~/.config/emkay-assist/ha.json`), so the kiosk's dashboard is logged in with it
too. The login is on *Where Emkay thinks* (`ovos.emkay_device.where.ha.*`) for a
speaker and a display.

The house's buttons need Home Assistant's rooms and devices, which ESPHome can't
list. So while the device is a display with Home Assistant, the page server
(`house.watch_ha_home()`, every 30 s) makes them a token of their own from that
login, once:

1. a fresh access token from the refresh token (`/auth/token`)
2. `auth/long_lived_access_token` over Home Assistant's WebSocket API, named
   *Emkay emkay-NNNN – house buttons (date)* – it shows under the user's profile
   in Home Assistant, and can be deleted there
3. `~/.config/emkay/ha-home.json` (mode 600, on the data partition): `{url, token}`

`hybrid_conf` makes `ovos-home-plugin-homeassistant` the brand of the device's
home with `credentials_file` set to that file (and `"emkay": true`, so only that
entry is taken away again), and ovos-phal is started again once the token is
there. The house's buttons ([ovos-skill-home-panel](https://github.com/emkay-voice/ovos-skill-home-panel))
then show Home Assistant's rooms, filling the screen.

## The screen

`emkay-screen.service` runs Chromium in `cage`, as a kiosk:

- **As Emkay Assist** – Home Assistant's dashboard (`http://127.0.0.1/screen`)
  with the extension in `/usr/share/emkay/assist/extension`. The face comes over it
  when LVA wakes, and it adds the screensaver and the night.
- **Otherwise** – the face, [ovos-gui-web](https://github.com/emkay-voice/ovos-gui-web),
  from the screen's own server (`/usr/local/lib/emkay/screen_server.py`,
  127.0.0.1:8099). `/starting.html` sends it on to the face with
  `faceurl.params()`:

| Parameter | What |
|---|---|
| `legacy=ws://127.0.0.1:8181/core` | ovos-gui's protocol, bridged to GUI-1 |
| `face` | the face (`~/.config/emkay/face`: emkay, visage, mark1, buddy, robot …) |
| `corners` | what happened?, listen, ⚙ (`http://127.0.0.1/?back={here}`: the device's page), ⌂ (`send:ovos.homepanel.show`, where the house's buttons run here) |
| `pages` | `http://127.0.0.1:8099/gui/{skill}/web/{page}.json`: skills' own pages, from OVOS' GUI cache (`~/.cache/ovos_gui`, web pages only) |
| `think`, `hear`, `voice` | where it thinks, hears and speaks, for the listening chip |

`screen_server.py` also proxies `/think/` (the device's page) and `/panel/`
(OpenVoiceOS' control panel) onto its own origin, and serves Emkay itself at
`/emkay/` where the image has it.

## The device's page

`emkay-house-page.service` (`house.py page 80`) serves **http://emkay-NNNN.local**:
described pages (`/usr/share/emkay/pages/*/controlpanel.json`, 14 languages)
drawn as Emkay draws its settings, unlocked with four digits the device says.
The pages are *Where Emkay thinks*, *The device* (face, restart, status), *Update*,
*Emkay Assist* (as a speaker with Home Assistant) and *Emkay Dev*.

**Emkay Dev**, for an hour at a time (`~/.config/emkay/emkay-dev.until`):
OpenVoiceOS' control panel (127.0.0.1:8088, behind the page), the whole panel
on port 8500 (`emkay-panel-full`), Emkay Terminal (port 8091), and **a skill of
your own**: a git address (GitHub, Codeberg, GitLab) or a PyPI name, installed with pip into
OpenVoiceOS' venv. `emkay-update` saves what was added (`name @ git+…` specs
too) and `emkay-extras.service` installs it again on the new side after an
update.

## Where things are

| Path | What |
|---|---|
| `/usr/local/bin/emkay-house`, `/usr/local/lib/emkay/house.py` | where Emkay thinks, the device's page, the switch |
| `/usr/local/lib/emkay/faceurl.py`, `screen_server.py` | the face's address, the screen's server |
| `/usr/local/sbin/emkay-esphome`, `/usr/local/lib/emkay/esphome_emkay.py` | the device in Home Assistant |
| `/usr/share/emkay/assist/` | Emkay Assist: its page server and the dashboard's extension |
| `/usr/share/emkay/pages/` | the device's described pages |
| `~/.config/emkay/` | `mode`, `form`, `face`, `ha-home.json`, the house's pairing |
| `~/.config/emkay-assist/ha.json` | Home Assistant's login |
| `chroot/setup.sh`, `requirements/device.txt`, `pins.env` | how the image is made, and what goes in it |
