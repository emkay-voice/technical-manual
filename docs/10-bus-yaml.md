# 10. docs/bus.yaml

Every emkay-voice repo that uses the bus has a `docs/bus.yaml` that
describes the messages it sends and hears. The rule and the format are in
the design guide,
[guide/bus.md](https://github.com/emkay-voice/design/blob/main/guide/bus.md).
This chapter covers how the manual uses the file.

## Why a file next to the code

The code shows *which* messages a repo sends and hears, but not what they
mean, what their data is, or names that are built while the code runs. The
description lives in the repo that owns the messages, so it changes in the
same commit as the code. The manual reads it every night and compares it
with the code.

## The format, in short

```yaml
# docs/bus.yaml
emits:                          # what this repo sends
  ovos.home.changed:
    when: a device's state changed (from the hub, or after a set)
    data:
      devices: "{id: {capability: value}} – only what changed"
listens:                        # what this repo hears and answers
  ovos.home.set:
    does: changes devices – absolute or relative values, checked against each capability
    data:
      changes: "{device id: {capability: value}}"
      transition_ms: optional
    reply: "{ok, results: [{id, ok, error?}]}"
  ovos.phal.sensor.get:
    does: answers with the browser's sensors
    owner: emkay                # an Emkay message under a name OVOS also uses
```

| Key | Under | Means |
|---|---|---|
| `when` | `emits` | when the repo sends it (required) |
| `does` | `listens` | what the repo does with it (required) |
| `data` | both | the data: `{key: meaning}`, or one line |
| `reply` | `listens` | what `<message>.response` carries |
| `example` | both | one message as JSON |
| `group` | `listens` | `read`, `control` or `admin` – what peers may lend it as (an offer's groups) |
| `owner: emkay` | both | an Emkay message under an OVOS-like prefix, so it isn't shown as OpenVoiceOS' |

OpenVoiceOS' own messages that the repo sends or hears (`speak`,
`recognizer_loop:utterance`, …) are listed too, with a line on what the repo
does with them. What they are is in OVOS'
[message spec](https://openvoiceos.github.io/message_spec/).

The messages a repo's control-panel page sends (`query` and `send` in
`controlpanel.json`) are heard by the repo, so they go under `listens`. A
message whose name is built while the code runs is written out:
`ovos.teacher.{id}.learners` for a pattern, or each name it can be.

## Drafting one

```sh
python tools/draft_bus.py ~/path/to/repo          # prints a draft
python tools/draft_bus.py ~/path/to/repo --write  # writes docs/bus.yaml
```

The draft lists every message the code sends and hears. Where the repo's
own Markdown already describes a message in a table (a row that starts with
the message in backticks, as in peers' and the home's `SPEC.md`), the text,
data and reply are taken from there. Everything else gets `TODO`, and the
names built while running are listed in a comment at the top. An existing
file is kept, and only what it lacks is added. Read the draft through
before you commit it.

## What the Health page checks

| Finding | Means |
|---|---|
| no docs/bus.yaml | the repo uses the bus and has no description |
| sent / heard in the code, not in docs/bus.yaml | a message is missing from the description |
| in docs/bus.yaml, not seen in the code | the description has an old message, or one the code builds while running (then it is only *to look at*) |
| with no description | `when` / `does` is missing or `TODO` |
| its control-panel page sends it, but nobody listens | a button or block on the repo's control-panel page that nothing answers |
| sent, but nobody in the family listens | may be right: a message for something outside the family |
| heard, but nobody in the family sends it | may be right: sent by OVOS, a GUI or the user's own automations |

The design audit reports a repo that has no `docs/bus.yaml`. The Health page
reports what is inside it.

A message heard by its prefix – code that takes every
`ovos.screen.settings.*` (`topic.startswith("ovos.screen.settings.")`,
`handlers[PREFIX + "get"]`) – counts as heard when the code has that prefix
as a string.

## The data, for other tools

Everything the made pages know about the messages, the components and the
settings is also one file, `https://emkay.ai/technical-manual/family.json`,
made every night with the pages:

| Key | What |
|---|---|
| `made` | when it was made |
| `m` | message → `d` what it does, `s` sent by, `h` heard by, `k` data keys, `o` OVOS' own, `u` its page |
| `c` | component → `f` owner/repo, `d` what it is, `k` kind, `v` version, `p` package, `n` messages, `l` languages, `e` what you can say to it |
| `s` | `component/setting` → `l` label, `h` hint, `t` type, `v` default, `o` choices, `w` where it is stored |

The pop-ups on these pages read it, and Emkay Terminal's `explain` brings a
copy along, so it works without a network.

## An issue in the repo

Every night the findings to fix (the table's first five kinds; the last
two are only notes) become an issue in the repo they are about, labelled
`technical-manual`: what doesn't agree, how to put it right, and a link to
the repo's page and its Health entry. The next night's check keeps the
issue up to date, and closes it when the code and `docs/bus.yaml` agree.
So anyone in the organisation can pick an issue with that label and fix the
repo – there is nothing to do on the issue itself.

What `docs/bus.yaml` lacks is in the issue as YAML too, ready to put in,
with the texts the code has. It is a draft: only someone who knows the repo
can say whether a text is right, and what it doesn't know says `TODO`.

`tools/issues.py` does it (without `--apply` it only says what it would
do). The workflow writes them as the GitHub App *Emkay technical manual*, or
with the secret `ISSUES_TOKEN`, a token that may write issues in the
emkay-voice repos.

## On a pull request

The same check can run on a repo's pull requests, so a new message without a
description is seen before it is merged. The repo has this file,
`.github/workflows/bus.yml`:

```yaml
name: docs/bus.yaml
on: pull_request
permissions:
  contents: read
jobs:
  bus:
    uses: emkay-voice/technical-manual/.github/workflows/bus.yml@main
```

A red check says what is missing, with the same draft, in the run's summary.
On your own machine it is `python tools/check_bus.py path/to/repo`.
