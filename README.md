# Prophet-Stories — قصص الأنبياء

Arabic (with English toggle) web app telling the stories of the prophets stage by stage: fully vowelled
narration, story maps, complete Quranic verses recited by Sheikh al-Husary, and sources limited to the
Quran, authentic hadith and Ibn Kathir. Plain static HTML — no framework, no build step. Installable as a PWA.

Live: https://prophets.elwazir.org/

## Run locally

Links are relative, so serve the folder rather than opening files directly:

```bash
python3 -m http.server 8000   # then open http://localhost:8000/
```

## Narration audio

Arabic narration is pre-generated into `audio/ar/` (see `CLAUDE.md` §11-د):

```bash
python3 tools/gen_narration.py      # generate missing clips (edge-tts)
python3 tools/check_audio.py        # must be clean before every commit
```

## Deploy

```bash
scripts/deploy_elwazir.sh
```

Stages only runtime files (HTML, manifest, service worker, icons, `audio/`) and rsyncs them to the
self-hosted Caddy server behind `prophets.elwazir.org`. Requires SSH access to the host.

Authoring rules (design tokens, page structure, sourcing rules) live in `CLAUDE.md`.
