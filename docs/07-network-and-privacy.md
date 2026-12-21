# 7. The network and privacy

What an Emkay sends out is something you can look at, not just a promise.
Five parts work together, and they behave the same in a browser and on a
Linux device:

| Part | Repo | Does |
|---|---|---|
| the network log in the browser | [emkay](https://github.com/emkay-voice/emkay) `web/netlog.js`, `py/emkay_mobile/netlog.py` | every request the OVOS worker makes, with the package that made it |
| the network log on a device | [ovos-network-log](https://emkay.ai/technical-manual/c-ovos-network-log.html) | the same log, in the same format, for a normal OVOS (Emkay Home runs it) |
| Guardian | [ovos-skill-guardian](https://emkay.ai/technical-manual/c-ovos-skill-guardian.html) | the voice: *"what did you send out today?"*, *"what just happened?"*, *"go offline"* – and the offer to go online for one question |
| the x-ray | [ovos-xray](https://emkay.ai/technical-manual/c-ovos-xray.html) | how each sentence was understood, step by step, on `ovos.xray.*` – what was heard, which pipeline stages tried it, who answered and what left the device (its network entries come from the log); Emkay's x-ray screen, Guardian and AI Teacher show it, on a normal OVOS too |
| the policy | [ovos-PHAL-plugin-netpolicy](https://emkay.ai/technical-manual/c-ovos-PHAL-plugin-netpolicy.html) | on Linux: per service, `direct` or `blocked`, enforced with nftables |

## The log

One entry per request, with when, the host, how much, and who asked (the
skill or plugin found on the call stack). The service is named in words. A
path, query, body, address or question is never logged. In Emkay the worker
logs every `fetch`: Python's requests go through pyodide-http and Emkay's
httpx transport, and `netlog.py` sets `emkayNetCaller` to the package
behind each request just before it is made. On a device, ovos-network-log
logs in each OVOS process (`OVOS_NETWORK_LOG`, `OVOS_NETWORK_LOG_FILE`,
`OVOS_NETWORK_LOG_BUS`) and sends the entries on the bus, so Guardian can
read them. Emkay Home keeps a week of them (`DATA/network.jsonl`).

## Local only

The same messages everywhere, sent by Guardian and its Privacy page:

```
ovos.local_only          {"enabled": bool}
ovos.local_only.status   {}  -> .response {"enabled", "stt", "tts"} (+ "error")
ovos.local_only.changed  {"enabled", "stt", "tts"}
```

- **In Emkay**, ovos-phal-plugin-browser answers them, and the worker's
  network layer refuses everything but the site itself (`web/netlog.js`,
  through `emkayNet`).
- **On Linux**, netpolicy blocks every service in the firewall, so a skill
  can't go around it.

Either way, if speech is a server plugin, local only moves to on-device STT
and TTS when they are installed. Otherwise it refuses, or says that speech
won't work. Going offline or online never needs the settings code. When a
question needs the internet, Guardian can offer to go online for that one
question, ask it again on the bus, and go offline again. This offer can be
switched off in the control panel and `settings.json`.

## Where Emkay hears and speaks

The page's privacy chip (`web/privacy.js`, with `py/emkay_mobile/privacy.py`)
reads from `mycroft.conf` which STT and TTS plugins are configured, and which
servers they use, the same way the plugins themselves read it. It shows:

- **on the device** – Whisper and Piper in the browser
- **sending to home** – the user's own Emkay Home
- **sending to server** – an external server

While a model downloads, Emkay says so. There is no silent fallback to a
server.

## Listening to the room

Room audio only reaches audio transformers on the device, and only while one
wants it ([chapter 3](03-emkay-in-the-browser.md#hearing)). A transformer
that needs speech to text (`use_stt`, e.g.
[overheard manners](https://emkay.ai/technical-manual/c-ovos-audio-transformer-plugin-overheard-manners.html))
gets Emkay's on-device STT. It never gets a server or the fallback. Emkay
shows on screen when it is listening to the room.

## The camera

The camera presence sensor (off until turned on) looks at a tiny grey copy of
the picture, and only then at a 320 px frame for faces, with YuNet in its
own worker. No picture is kept or leaves the device (`web/presence.js`).
