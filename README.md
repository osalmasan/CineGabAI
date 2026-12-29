# CineGabAI

![CineGabAI — Your vision. Intelligently directed.](brand/CineGabAI.png)

[Brand assets](brand/README.md) · [Visual identity guide](brand/identity.html)

CineGabAI is a cinematic travel agent for Codex. Its director coordinates 15 specialist skills for footage discovery, editing, grading, music, sound and delivery in DaVinci Resolve. The logo identifies the software. Your films keep their own opening, closing and sound. Start with the director. Call a specialist directly for a focused revision.

## Free for personal use

CineGabAI is source-available under the [Personal Use License 1.0](LICENSE). Individuals may study and privately modify the software, make personal films and share them without monetization. Your footage and original work remain yours. No credit is required.

Paid client work, creator monetization, sponsored work, organizational use, resale and commercial hosting require [separate written permission](COMMERCIAL-LICENSE.md). Use of the logo and artwork is covered separately by the [brand license](BRAND-LICENSE.md).

[Trademark policy](TRADEMARK.md) · [Notices](NOTICE) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## Getting started

[Start or resume a project](docs/agent.md) with saved preferences, phase routing, review and delivery checks.

**Already set up?** Open a new Codex thread in this checkout, replace the brackets and try this first.

> CineGabAI, review [footage folder] for a 45-second travel film. Give me three openings with different payoffs, each backed by source timecodes and a location sound. Recommend one. Analysis only. Use free local tools and keep the answer under 250 words.

In this checkout, AGENTS.md routes CineGabAI requests to the agent. In another workspace, use the installed `$cinematic-travel-director` skill directly.

See the [prompt playbook](docs/prompts.md) for a supplied song, original score, Resolve build, revisions, blind comparison and delivery.

## Setup on macOS

### 1. Choose a permanent checkout

Clone the repository to a permanent location. Substitute your clone URL for REPOSITORY_URL.

```sh
git clone -b main "$REPOSITORY_URL" "$HOME/CineGabAI"
cd "$HOME/CineGabAI"
git status --short --branch
```

The repo includes skill instructions, helpers, effect and look assets, documentation and tests. Bring your own footage, cleared music and Resolve project backups separately. Keep caches and exports outside the checkout.

### 2. Check prerequisites

Use Codex with local skills enabled. For the full helper suite, install Git, Python 3.12, uv, Node.js and Apple Command Line Tools for Swift. Run `xcode-select --install` if the Apple tools are missing. Check availability in Terminal.

```sh
git --version
python3.12 --version
uv --version
node --version
swiftc --version
```

The tested live editing setup uses an existing Resolve Studio installation. No paid plug-ins or asset subscriptions are needed. Codex access and Studio are separate from this repo. Live control on Resolve Free is unverified. You can still plan edits from accessible media without a live bridge.

### 3. Link the skills

Run from the repo root. Existing names are left untouched. Keep this checkout in place.

```sh
mkdir -p "$HOME/.codex/skills"
for dir in "$PWD"/skills/*; do
  dest="$HOME/.codex/skills/${dir##*/}"
  if [ ! -e "$dest" ] && [ ! -L "$dest" ]; then ln -s "$dir" "$dest"; fi
done
```

Run `python3.12 tests/check.py skills installed media`. If a link fails, inspect it with `ls -ld "$HOME/.codex/skills/cinematic-travel-director"` or substitute the failing name. Check where it points before replacing anything. Open a new Codex thread after installing.

### 4. Prepare local analysis

Follow [Free local optimization](#free-local-optimization) once to cache the Python packages and vocabulary. Return here for live edits. The [original score smoke test](skills/cinematic-composer/references/render.md) also uses the macOS CoreAudio instrument bank.

### 5. Connect Resolve for live edits

Open Resolve with a test project and timeline. Run `codex mcp get davinci_resolve` in Terminal. If the entry is missing and the bundled executable exists, register it once using the example path below.

```sh
server="/Applications/DaVinci Resolve Studio.app/Contents/Applications/ResolveMCP"
if test -x "$server" && ! codex mcp get davinci_resolve >/dev/null 2>&1; then
  codex mcp add davinci_resolve -- "$server"
fi
codex mcp get davinci_resolve
```

Restart Codex after registration. In a new thread, verify the live connection before authorizing changes.

> CineGabAI, read only. Check Resolve status, current project, timeline and frame rate. Tell me which live connection answered. If unavailable, stop and report the missing capability.

If the name differs from the open project, stop. If the tool is missing, confirm the executable path, enabled entry and open Resolve session. Registration alone cannot verify playback or editing. Continue with a folder-based plan while offline. The separate `resolve-post-production` skill supplies grading safeguards. Without it, keep Resolve grading advisory.

## Verification

Run `python3.12 tests/check.py skills installed media` from this directory. Tests create temporary synthetic media. They do not write to Resolve.

- [Footage analysis](skills/footage-intelligence/SKILL.md) covers local sampling and limitations.
- [Director](skills/cinematic-travel-director/SKILL.md) maps every role to its handoff.
- [Timeline editor](skills/resolve-timeline-editor/SKILL.md) specifies the edit CSV. End frames are exclusive. Sync cue position equals record start plus source cue minus source in. Check this independently of total duration.
- [Review](skills/cinematic-critic/SKILL.md) requires playback evidence. [Delivery](skills/delivery-supervisor/SKILL.md) checks the rendered file.

The tools do not infer story from filenames, automatically inspect every frame or certify a finished film from an edit list.

## Free local optimization

The installed director now routes through [local handoffs](skills/cinematic-travel-director/scripts/workflow.md) and [compact Resolve reads](skills/cinematic-travel-director/scripts/mcp.md). The existing Swift sampler remains available. No new paid services, credentials or companion models are required.

On a fresh machine install uv, Python 3.12, Swift and Node.js. From this checkout run the following once with network access for free Python wheels and OpenAI's public tokenizer vocabulary. No footage is required at setup.

```sh
S=skills/cinematic-travel-director/scripts
uv run --python 3.12 "$S/travel.py" setup
uv run --python 3.12 --with av==19.1.0 --with numpy==2.6.0 --with pillow==13.0.0 --with tiktoken==0.14.0 python -c 'import av,numpy,PIL,tiktoken'
```

Use offline commands afterward. The helpers operate locally. Sending previews or text into Codex still uses model context. Keep only authorized material in the workflow.

```sh
travel_python() {
  uv run --offline --python 3.12 --with av==19.1.0 --with numpy==2.6.0 --with pillow==13.0.0 --with tiktoken==0.14.0 python "$@"
}
travel_python -m unittest discover -s tests -p 'test_*.py'
python3.12 tests/check.py skills installed media
node tests/bridge.mjs
travel_python tests/benchmark.py
```

The benchmarks use generated media, mock timelines and a synthetic catalog. See [results and methodology](docs/benchmark.md). Keep project data in a private directory outside source media and version control. Scans rehash files and reuse matching previews. Old versions of notes, thumbnails and decisions can remain on disk. They are private working data. A project cache should never be the only copy of important creative notes.

### Usage monitoring

For current-thread counters, run `python3 "$S/meter.py" "$P/usage" start` inside Codex with P set to the private project directory. Repeat after each phase, replacing start with the completed phase. The meter reads only the current local rollout, records counts and labels, and depends on the host reporting cumulative usage. Cached input is part of input. Uncached input is the difference. Turn boundaries may lag. Concurrent activity in the same thread can affect a delta. Separate agent sessions are excluded.

## Cinematic effects

The [effects director](skills/cinematic-effects-director/SKILL.md) joins the travel workflow after assembly and before picture lock. Ask it directly for a single shot or let the director call it during a full edit.

> CineGabAI, plan a tropical arrival. Compare the clean cut with a motivated transition and a sound-led alternative. Protect the first smile and splash sync. Show the cues before editing.

> $cinematic-effects-director Check whether this doorway can hide a cut. Prioritize believable motion and preserve the original. Planning only.

Use Python 3 from the repository root. The helpers need no network or packages.

```sh
FX=skills/cinematic-effects-director
python3 "$FX/scripts/cue.py" style tropical
python3 "$FX/scripts/cue.py" join 8 5 3
python3 "$FX/scripts/cue.py" slow 48 24 0 48 24 120
```

The eight-frame centered join is short one incoming frame. Test six frames or a clean cut. The one-to-one slow cue uses interpreted and timeline rates followed by source in, exclusive out, source peak and record peak. It returns [96,144) at 50%. Use 24 instead of 48 if the media is already interpreted at 24 fps. Confirm native cadence and sound in playback. Never use this calculator for variable retimes.

The [two optional assets and research notes](docs/effects.md) include limitations, compatibility and verification. They are kept inside the skill. No Resolve library changes are required to use the planning workflow.

## Cinematic look director

The [look director](skills/cinematic-look-director/SKILL.md) coordinates palette selection with the colorist, effects director and blind reviewer. It adds an optional look phase to the existing local handoff. Use it after technical balance and before final delivery.

> $cinematic-look-director Compare tropical and natural treatments for a beach reunion. Keep the first smile natural, preserve detail in bright water and hold any shots with unknown encoding. Planning only.

The following local commands require Python 3.9 or later. Choose a new output path. Building a file does not install it or change a project.

```sh
LOOK=skills/cinematic-look-director/scripts/looks.py
python3 "$LOOK" list
python3 "$LOOK" show tropical
python3 "$LOOK" build tropical "$HOME/Movies/MyTropicalPreview"
```

See [pipeline and match input](skills/cinematic-look-director/references/pipeline.md), [application and review](skills/cinematic-look-director/references/acceptance.md) and [the ten-look live benchmark](docs/looks.md). These are creative SDR transforms. Confirm a bounded Rec.709 gamma 2.4 stage first. Retain the original media and installed LUT paths when reopening QA projects.

## Music-led edits

The [music supervisor](skills/music-supervisor/SKILL.md) spots an authorized recording or briefs the [composer](skills/cinematic-composer/SKILL.md) on an original cue. A title or artist reference guides the palette. Supply the actual licensed recording for song-specific edits. Keep score, Foley, atmosphere, transitions and location stems separate. For the free offline Mac path see [render instructions](skills/cinematic-composer/references/render.md). No existing song is bundled.

> $music-supervisor Map my supplied song to this timeline. Keep the vocal clear and save the chorus for the river reveal.

> $cinematic-composer Write a new dream-pop cue over my locked cut. Leave the laugh exposed and return with a wider arrangement.
