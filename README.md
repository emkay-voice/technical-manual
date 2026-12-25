# The Emkay technical manual

<img src="images/icons/emkay.png" width="64" align="right">

The complete technical reference for the Emkay family: what every part does,
its settings and configuration, the bus messages it sends and hears, and how
the parts fit together.

It is not the [Emkay manual](https://emkay.ai/manual/). That one is for
reading from the start – the idea first, then how. This one is for looking
things up, and it doesn't make things easy: it says exactly what is there.

Read it at **[emkay.ai/technical-manual](https://emkay.ai/technical-manual/)**.

## Written chapters

1. [How this manual works](docs/01-how-this-manual-works.md) – what is written and what is made from the code, OpenVoiceOS' part and Emkay's
2. [The family](docs/02-the-family.md) – the parts, the repos, what runs where
3. [Emkay in the browser](docs/03-emkay-in-the-browser.md) – the page, the workers, Pyodide, the bus, speech, storage
4. [Emkay Home](docs/04-emkay-home.md) – the services, the house page, pairing, certificates
5. [Emkays together](docs/05-together.md) – satellite, sharing with the house (peers), My Emkay (sync), Home Assistant
6. [The home](docs/06-the-home.md) – the home contract, brands, events
7. [The network and privacy](docs/07-network-and-privacy.md) – the network log, Guardian, local only, the policy
8. [Emkay Dev](docs/08-emkay-dev.md) – Blocks, Code, Terminal, the store
9. [Build, test and release](docs/09-build-test-release.md) – CI, PR builds, versions, PyPI
10. [docs/bus.yaml](docs/10-bus-yaml.md) – how a repo describes its bus messages, and how this manual checks them
11. [Images](docs/11-images.md) – Emkay and Emkay Home on a machine of their own: the disk, what is yours, updates and the way back
12. [emkay-bootable](docs/12-emkay-bootable.md) – one image, three places to think: speaker or display, the device in Home Assistant, Home Assistant's login and the house's buttons, the screen

## Made from the code

These pages are made every night from the repos themselves
([`tools/scan.py`](https://github.com/emkay-voice/technical-manual/blob/main/tools/scan.py), [`tools/build.py`](https://github.com/emkay-voice/technical-manual/blob/main/tools/build.py)), so
they say what the code says that day:

- **Components** – every repo: package, plugin type, entry points,
  dependencies, settings, intents, contracts, and the bus messages it sends
  and hears, with a diagram and a link to each line in the code
- **Bus messages** – every message, by namespace: who sends it, who hears it,
  its data, and what it is for
- **Settings and configuration** – every setting a user can change, and the
  `mycroft.conf` Emkay and Emkay Home ship
- **Health** – where the code and the descriptions don't agree
- **Search** – one box on every page; the results are grouped by where they
  are: chapters, components, bus messages and settings

What belongs to OpenVoiceOS itself is linked, not repeated:
[the OVOS technical manual](https://openvoiceos.github.io/ovos-technical-manual/)
and [the OVOS message spec](https://openvoiceos.github.io/message_spec/).

The same tools make [OVOS Atlas](https://emkay.ai/atlas/) – the whole
OpenVoiceOS ecosystem and the community's skills and plugins, read from the
code the same way every night.
Its map can show Emkay alone, with the OpenVoiceOS services Emkay talks with:
[Emkay](https://emkay.ai/atlas/#set=/atlas-sets/emkay.json),
[Emkay Home](https://emkay.ai/atlas/#set=/atlas-sets/emkay-home.json) and
[Emkay with everything](https://emkay.ai/atlas/#set=/atlas-sets/emkay-everything.json) –
the lists are made every night from Emkay's own (emkay.ai's `tools/atlas_sets.mjs`).

## Building it

```sh
pip install markdown pyyaml
python tools/scan.py      # clones the repos (gh) and reads them -> data/catalog.json
python tools/build.py     # -> site/, open site/index.html
```

With `pip install --pre ovos-spec-tools` the scanner also gives each English intent's number of
sentences and runs `ovos-spec-lint` on every `locale/`. `universe: true` in `site.yaml` puts a
map of every repo on the front page ([`tools/universe.py`](https://github.com/emkay-voice/technical-manual/blob/main/tools/universe.py), needs numpy) –
OVOS Atlas has it.

`python tools/scan.py --only ovos-PHAL-plugin-home` reads one repo;
`--local ~/path/to/checkout` reads a checkout as it is. Which repos are read
is in [`sources.yaml`](https://github.com/emkay-voice/technical-manual/blob/main/sources.yaml).

## License

Apache-2.0 – see [LICENSE](https://github.com/emkay-voice/technical-manual/blob/main/LICENSE).

Made by [emkay-voice](https://github.com/emkay-voice).
