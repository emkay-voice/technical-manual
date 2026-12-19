# 3. Emkay in the browser

Repo: [emkay-voice/emkay](https://github.com/emkay-voice/emkay) – page side in
[`web/`](https://github.com/emkay-voice/emkay/tree/main/web), Python side in
[`py/emkay_mobile/`](https://github.com/emkay-voice/emkay/tree/main/py/emkay_mobile).
The made page: [emkay](https://emkay.ai/technical-manual/c-emkay.html).

Emkay is a stock ovos-core, ovos-gui and ovos-audio running in Pyodide
(CPython compiled to WebAssembly) in a Web Worker, with the browser tab as
its screen, microphone, speaker and "hardware". Each module's docstring says
what it does and why; this chapter is the map.

<img src="../images/diagrams/browser.svg" alt="The page and its Web Worker with Pyodide running OVOS" width="760">

## What runs where

| Context | File | Owns |
|---|---|---|
| **The page** (the tab) | `web/index.html`, `web/app.js` | the screen (ovos-gui-web), microphone, speaker, Emkay's menus, the control panel's iframe, WebRTC (peers) |
| **OVOS worker** (module Web Worker) | `web/worker.js` → `py/emkay_mobile/worker_main.py` | Pyodide: the bus, ovos-core with its pipeline and skills, ovos-gui's NamespaceManager, the listener/audio halves, the PHAL plugins |
| **Speech worker** | `web/speech-worker.js` | ONNX models: Whisper (STT), Piper (TTS), machine translation – started the first time one is needed, so ONNX doesn't hold up Python |
| **Wake-word worker** | `web/wakeword.js` | openWakeWord on onnxruntime-web |
| **Presence worker** | `web/presence-worker.js` | face detection (YuNet), only when the camera presence sensor is on |
| **Service Worker** | `web/sw.js` | the cache, and the control panel's "network": its iframe's requests are answered by the panel app in the OVOS worker |

## The page ↔ worker protocol

`postMessage` both ways (`web/worker.js` header, `worker_main.py` docstring):

```
page -> worker   {id, cmd, ...args}                        a command
worker -> page   {id, result} | {id, error}                its answer
                 {kind: "status", text, progress}          boot progress
                 {kind, payload[, data]}                    from OVOS:
                   "gui"    one GUI-protocol message for the screen
                   "audio"  speech to play: JSON metadata + WAV bytes
                   "bus"    one of the few bus events the page reacts to itself
                   "phal"   from ovos-phal-plugin-browser: a level, or a request ({"request": "location"})
                   "peers"  for the page's WebRTC connections (peers_link.py ↔ web/peers.js)
```

The page never sees the whole bus: Python forwards only what the page acts
on. A page-side feature that needs the bus (Emkay's menus, Emkay Dev,
the terminal) asks through a command.

## Boot

1. `web/boot/` (app.emkay.ai/boot) picks the build: newest `main`, the
   newest stable release, an earlier build, a PR test build, or safe mode.
2. `web/worker.js` loads Pyodide and the packages listed in `build.json`
   (written by `tools/build_site.py`), unpacks the site's bundle and mounts
   `~/.config` and `~/.local` from IndexedDB.
3. `browser.install()` makes the one-threaded Python look like a host
   ([below](#no-threads)).
4. `boot.py` runs `ovos_core.__main__.main()` without the websocket: the
   same SkillManager, IntentService, pipeline plugins and skills, the same
   `mycroft.conf` layering – on ovos-utils' **FakeBus**, which delivers every
   message in-process, since a browser can't open a server socket.
5. `gui.py` starts ovos-gui's NamespaceManager with the page as an
   in-process GUI client (same GUI protocol, no socket);
   `speech.py`/`listener.py` start the halves of ovos-dinkum-listener and
   ovos-audio a browser needs; `ovos-phal-plugin-browser` and any installed
   PHAL plugins (`phal_extra.py`) start as the PHAL service would.
6. Skills load; teachers don't until first needed (`lazy_teachers.py`).
   Padatious loads networks trained in CI (`tools/build_intent_cache.py`)
   instead of training them.
7. Half a minute later `updates.py` looks for newer releases of what was
   installed in Emkay.

## <span id="no-threads"></span>A one-threaded Python as an OVOS host

`browser.py` – the details are in its docstring and in the emkay README's
[How the browser differs from a device](https://github.com/emkay-voice/emkay#how-the-browser-differs-from-a-device):

| OVOS assumes | In Emkay |
|---|---|
| `ThreadPoolExecutor.submit` | runs at once, returns a finished Future |
| `threading.Timer` | `loop.call_later` on the browser's event loop |
| `threading.Thread` | the body runs later on the loop, or at once when joined; endless service loops aren't started |
| `Event.wait`, `time.sleep`, `Condition.wait`, `join` | with **JSPI** (Chrome/Edge 137+, Firefox 153+, Safari 27+) they really wait – Python is suspended and the worker keeps running; without JSPI they return at once (noted in `SKIPPED_WAITS`), and on-device speech can't run |
| native wheels | pure-Python stand-ins in `py/emkay_mobile/shims/` for packages with no WebAssembly build |
| `pip install` in a subprocess | `pip.py`: pure-Python wheels from PyPI into `~/.local` (IndexedDB), through ovos-core's own installer – `SkillsStore._run_pip` is the one method replaced |
| `requests` / `urllib` / `httpx` | through the browser's fetch (pyodide-http, `httpx_fetch.py`); every request goes in the network log (`netlog.py`, `web/netlog.js`) |
| a port for the control panel | `panel.py`: the stock ovos-control-panel's FastAPI app called as ASGI from the Service Worker |

Speed-ups that matter only in WebAssembly (padaos regexes cached, template
expansion once, chronologia loading one language) are in `re_cache.py`,
`padaos_*.py`, `spec_speed.py`, `chronologia_speed.py`, `m2v_speed.py`. None
changes an answer.

## Hearing

`web/wakeword.js` hears the wake word and records the question as 16 kHz
mono PCM. `speech.py` sends what ovos-dinkum-listener sends
(`recognizer_loop:wakeword`, `recognizer_loop:record_begin`,
`recognizer_loop:record_end`), runs the configured STT plugin and puts the
text on the bus as `recognizer_loop:utterance`.

`listener.py` adds what dinkum does with the audio: audio transformers
named in `listener.audio_transformers` get room audio while waiting
(`feed_audio`) and the question before STT (`feed_speech`, `transform`);
the page sends room audio only while a transformer wants it. Listening
modes as dinkum has them – `wakeword`, `hybrid`, `continuous`, `sleeping` –
answer `recognizer_loop:state.get` and change on `recognizer_loop:state.set`.

STT plugins: [ovos-stt-plugin-whisper-browser](https://emkay.ai/technical-manual/c-ovos-stt-plugin-whisper-browser.html)
(on the device, a model per language from [stt-models](https://github.com/emkay-voice/stt-models)),
[ovos-stt-plugin-browser](https://emkay.ai/technical-manual/c-ovos-stt-plugin-browser.html)
(the browser's own recognition), OVOS' servers, or the house.

## Speaking

On `speak`, `speech.py` does what ovos-audio does: dialog transformers, the
configured TTS plugin, TTS transformers (ovos-audio's own services). The WAV
goes to the page as an `"audio"` post; the page plays it and reports start
and end, and `speech.py` sends `recognizer_loop:audio_output_start` /
`_end` as ovos-audio does, so the face talks and rests as on a device.

TTS plugins: [ovos-tts-plugin-piper-browser](https://emkay.ai/technical-manual/c-ovos-tts-plugin-piper-browser.html)
(on the device), [ovos-tts-plugin-browser](https://emkay.ai/technical-manual/c-ovos-tts-plugin-browser.html)
(the browser's `speechSynthesis`), OVOS' servers, or the house.

Music, radio and podcasts go through ovos-audio's `AudioService` with
[ovos-audio-plugin-browser](https://emkay.ai/technical-manual/c-ovos-audio-plugin-browser.html)
as its player: each command is an `ovos.audio.browser.*` message, played in
an `<audio>` element (`web/media.js`).

## The screen

`gui.py` makes the page an in-process ovos-gui client; the page hands the
stream to [ovos-gui-web](https://emkay.ai/technical-manual/c-ovos-gui-web.html)
as its legacy GUI socket. ovos-gui is held at 1.5.4a1 (the legacy protocol);
gui-web's `LegacyBridge` takes the face's topics straight from the core bus.
The face follows [OVOS-FACE-1](https://github.com/OpenVoiceOS/architecture)
(`ovos.face.cue`, `ovos.face.expression`).

## The device

[ovos-phal-plugin-browser](https://emkay.ai/technical-manual/c-ovos-phal-plugin-browser.html)
is the PHAL plugin whose hardware is the tab: volume (`mycroft.volume.*` as
ovos-PHAL-plugin-alsa), location (as ovos-phal-plugin-ipgeo, from the
browser's geolocation), power and factory reset (as ovos-PHAL-plugin-system),
connectivity, sensors (`ovos.phal.sensor`), camera (`ovos.phal.camera.*`),
presence, MIDI input (`ovos.midi.input`), kiosk and local only. The page side
is `web/device.js`; requests cross as `"phal"` posts.

## Storage

| Where | What | Kept in |
|---|---|---|
| `~/.config/mycroft/mycroft.conf` | the user's configuration layer | IndexedDB |
| `~/.config/mycroft/skills/<id>/settings.json` | skills' settings | IndexedDB |
| `~/.local/share/…` | skills' data, the teachers' learners | IndexedDB |
| `~/.local/lib/python3.x/site-packages` (`pip.USER_SITE`) | what was installed in Emkay; first on `sys.path` | IndexedDB |
| the site bundle | what shipped with the build (can't be uninstalled) | the browser's cache |
| Cache API | speech, wake-word and translation models | the browser's cache |

The control panel's Backup page saves the files; `whole.py` packs everything
(config with codes and connections, settings, data, what was installed) into
one file to move to another device. A *setup* (`setup.py`, `?setup=`) is the
light, shareable kind: language, skills, a few settings, no secrets.

## Configuration layers

As on any OVOS device: defaults (ovos-config) → the system layer Emkay ships
(`requirements/` and the site's `mycroft.conf`, see
[Settings and configuration](https://emkay.ai/technical-manual/settings.html)) →
the user's `~/.config/mycroft/mycroft.conf`. `profile.py` picks **Emkay
Light** on a device with little memory: lighter speech, and the heaviest
things off. The page's privacy chip (`web/privacy.js`, `privacy.py`) shows
where hearing and speaking happen, read from the configuration as the
plugins read it.

## Versions and builds

The site is built by `tools/build_site.py` in CI: every push to `main` is
app.emkay.ai; each PR gets a test build at `app.emkay.ai/pr/<n>/`, listed in
`/boot/`. See [chapter 9](09-build-test-release.md).
