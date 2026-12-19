# 9. Build, test and release

## Skills and plugins

From [the design guide](https://github.com/emkay-voice/design/blob/main/guide/repo.md):

| | |
|---|---|
| Default branch | `main` in every repo, with work in a branch and a PR to `main` |
| Versions | `0.1.0a1`, `0.1.0a2` … while alpha, then `0.1.0`. The version lives only in `pyproject.toml` |
| CI | `.github/workflows/publish.yml` builds and tests (`pytest`, `tests/`) every push to `main` |
| Release | a tag `vX.Y.Z` matching the version publishes to PyPI with trusted publishing |
| Golden utterances | `test/end2end/golden_utterances_<lang>.jsonl` for every language a skill speaks (`utterance`, `lang`, `skill_id`, `intent_label`), drafted by design's `tools/golden.py` |
| Translations | OVOS Localize; the OVOS Localize app must have access to the repo |
| Bus messages | `docs/bus.yaml` ([chapter 10](10-bus-yaml.md)) |
| A default skill or plugin | a non-alpha release, green tests on `main`, and golden utterances that reach it in Emkay's nightly routing test with every default loaded together |
| Concept | topic `concept` plus a note under the README's first line, until it is used for real or released as an alpha |
| Not reviewed | a skill whose texts need experts says so in the README, the control panel and the store. Its workflow refuses a final release until it is reviewed |

The design audit ([`tools/audit.py`](https://github.com/emkay-voice/design/blob/main/tools/audit.py),
daily) keeps one *Design audit* issue in emkay-voice/design up to date with
what is missing.

## Emkay itself

In [emkay](https://github.com/emkay-voice/emkay) `.github/workflows/`:

| Workflow | Does |
|---|---|
| `pages.yml` | on `main` and on PRs: wheelhouse, padatious intent cache (one job per language), site, browser tests and probes. It deploys only from `main` (app.emkay.ai). A PR run takes about 65–85 min |
| `test-builds.yml` | from `main`, after a PR build passes or a PR closes: puts the site together and deploys it in 2–3 min. It builds nothing itself |
| `test-builds-closed.yml` | starts the above when a PR closes |
| `routing.yml` | after the nightly build: every skill a fresh Emkay runs, loaded together in headless Chrome, one job per language; each skill's golden utterances must reach it (ovos-routing-judge). Keeps one issue, *Routing of Emkay's skills* |
| `release.yml` | a tag `vX.Y.Z` (matching `VERSION`): the GitHub release with the commits since the last tag. Its `emkay-lock.txt` is the exact set of versions it was built from; copied to `held-versions.txt`, builds use those until it is removed |

Builds on app.emkay.ai:

| Path | What |
|---|---|
| `/` | the newest build of `main` |
| `/b/<n>/` | the latest earlier builds (at least the one before the newest is kept) |
| `/stable/` | the newest release |
| `/pr/<n>/` | a test build of an open PR, from branches in emkay-voice/emkay only, never forks; at most 6 |
| `/boot/` | choose between them, or start in safe mode |

Each build costs about 180 MB, mostly the bundle, within a 900 MB budget.
Old builds go first, then the oldest test builds. All builds share the
browser's storage (settings and models). `tools/try_branch.py` serves a
checkout's `web/` against app.emkay.ai for a quick look without a build. A
PR with a new feature brings its own probe (`tools/probes/`).

## Emkay Home

[emkay-home](https://github.com/emkay-voice/emkay-home) builds its images in
CI and has an end-to-end workflow: a house is started, an Emkay is paired,
and `tools/speak.py` makes the house say something and hear it back. Its
`skills.list` is kept in step with Emkay's `requirements/` by
`tools/sync_profile.py`.

## This manual

[technical-manual](https://github.com/emkay-voice/technical-manual)'s
`pages.yml` runs every night and on every push: `tools/scan.py` reads every
repo at its default branch, `tools/build.py` makes the site, and GitHub
Pages serves it at emkay.ai/technical-manual. The Health page shows where
the code and `docs/bus.yaml` don't agree.
