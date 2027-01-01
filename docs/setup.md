# Manual setup and troubleshooting

[Quick start](../README.md) · [Prompts](prompts.md) · [First film](../README.md#your-first-film)

Use this guide to inspect the setup steps or configure a client yourself. Run Terminal commands from the repository root.

## Choose the Resolve target

For offline camera discovery see [camera inventory setup and Windows paths](camera-intelligence.md).

Use the same checkout and installer for all modes. Run `./install.sh` and choose the local-only client for planning without a bridge. Run `./cinegabai doctor` to check the installation. With a supported Studio desktop install and ResolveMCP configured, open Resolve and run `./cinegabai doctor --live` for read-only verification. Free users can use offline planning and manual application. Skip external control setup on unsupported builds.

```sh
./cinegabai harbor start "Harbor short" --edition free
./cinegabai harbor edition portable
./cinegabai harbor edition
```

For an existing project omit start and substitute its slug. Choose free, studio, portable or auto. Upgrading requires the new Python modules and refreshed or linked skills. No license, media or journal migration is required. See [Resolve editions](resolve-editions.md) for live detection, fallbacks, limitations and portability checks.

## Install or upgrade the independent critic

Use a checkout of v1.6.0 or later on macOS with Python 3.12, uv, Swift and an Apple silicon Mac suitable for local vision. On a clean tracking branch, update with `git pull --ff-only`. For a fresh install follow the [README](../README.md#getting-started). Keep the entire checkout including its Python modules. A copied skill alone cannot compute the measurements.

Run `./install.sh` and select your client. Use Custom with media analysis and local vision, or Full Cinematic with those components enabled. The first setup needs network access for dependencies and Qwen weights. Allow space for the model and cache. Existing installations with these components can keep them. Restart the client and open a new thread after updating. Verify locally with the following commands.

```sh
./cinegabai --version
./cinegabai doctor --client codex
./cinegabai doctor --verify-model
./cinegabai smoke
python3.12 cinegabai.py sample critic --help
```

Substitute your client ID for Codex. Manual clients should reload the [reviewer skill](../skills/cinematic-critic/SKILL.md). The help should list `--color-source`. Smoke exercises offline routing. A complete stereo pass also requires an independent reviewer with synchronized, monitored playback. Existing stereo scans need a current critic packet and verdict before delivery. Keep the reviewed files available. Silent picture-only review still follows its own path.

At stereo review run scan, screen, one reading per reviewer, critic and one verdict per reviewer. Keep Qwen as the default observer. No additional model is needed. For a real project at review, use the [offline helper](#free-local-optimization) and [review commands](av-review.md#independent-audiovisual-critic). Supply a frame-aligned reference for each proof to enable same-frame cheek comparisons, surrounding color checks, white-balance drift and exposure steps. Omit the reference for render-only review.

## Installation shortcuts

Run one command from the checkout. Client and profile flags skip their respective menus. Prompts for downloads and configuration changes remain interactive.

```sh
./install.sh --client local --profile essential
./install.sh --client codex --profile full
./install.sh --client claude --profile custom
```

Client IDs are `codex`, `claude`, `claude-code`, `cursor`, `vscode`, `manual` and `local`. Full and Custom offer free components individually. Homebrew provides system tools if available. Declining or failing an optional step leaves basic planning available. Rerun Custom after correcting a missing prerequisite. The launcher always needs Python 3.12, even for Local only.

Install locations under `~/.local/share/` include `cinegabai-hf`, `cinegabai-scout` and `cinegabai-mlx`. Check the displayed npm prefix before approval if you already set HF_HOME. Python packages use uv caches or dedicated environments. The wizard does not install desktop clients, edit shell startup files or download footage. See the [diagnostic commands](../README.md#diagnostics).

## Verify your client

Run `./cinegabai doctor --client codex` after linking, or use your chosen client ID. Codex verifies the 21 skill links. Claude Desktop and Cursor check the optional server registration. Manual clients get local checks only. Tool paths indicate detection. They do not prove that a browser can render, that a model fits memory or that a chat can delegate.

Restart the client and open this checkout. For a client without folder access, supply only approved notes and the director skill. In a supported agent session try this prompt.

> CineGabAI, use project onboarding-demo. Review title placement and sound design independently for a fictional boat leaving at dusk. Work offline and leave Resolve alone. Show which specialists actually ran and summarize their evidence.

Look for two independent specialist runs in the client. Check `./cinegabai queue status --project onboarding-demo` for their results. If delegation is unavailable, expect a labeled sequential review. This prompt creates queue records and can use your client's allowance. It also pauses shared Resolve access. The standalone smoke test uses temporary storage and leaves shared policy unchanged.

## If setup stops

- **Python or uv missing** — Install Python 3.12 or uv, reopen Terminal and rerun `./install.sh`. Node and Swift support extra tests. The sample only needs Python 3.12.
- **Link conflict** — Inspect the path printed by the wizard. Keep an existing working checkout or deliberately move the conflicting link before retrying. Existing names are never silently replaced.
- **Unable to cache packages** — Check connectivity and free space. Retry the two commands under [Free local optimization](#free-local-optimization). Do not supply API credentials.
- **Resolve unavailable** — Open a project and timeline, then try `./cinegabai doctor --live`. Keep the actual client closed during settings edits. The installer backs up existing configuration beside the file as a private `.bak`. It preserves unrelated settings and stops on conflicting registrations. Merge JSON with comments manually.
- **Update** — With a clean checkout run `git pull --ff-only`, then rerun `./install.sh` and `./cinegabai doctor`. Keep the checkout path unchanged.
- **Disconnect** — Remove only the links you created that still point to this checkout. If you registered the server here, use `codex mcp remove davinci_resolve` or remove only that entry from your client settings. Compare backups before restoring anything. Leave your journals, media and Resolve projects intact.

## Setup on macOS

### 1. Get the files

Use an unused destination. If you already have a checkout, open it in Terminal and skip cloning. Keep footage, journals and project backups outside Git.

```sh
git clone -b main https://github.com/osalmasan/CineGabAI.git "$HOME/CineGabAI"
cd "$HOME/CineGabAI"
git status --short --branch
```

### 2. Check prerequisites

For a manual planning session, read the Markdown files directly. For the CLI, use Python 3.12. The full local checks also need Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js and Swift. If Apple’s developer tools are missing, run `xcode-select --install`.

```sh
git --version
python3.12 --version
uv --version
node --version
swiftc --version
```

Run the commands below from the repository root. Follow [Free local optimization](#free-local-optimization) to prepare analysis and run the offline tests. The [original score smoke test](../skills/cinematic-composer/references/render.md) uses the macOS CoreAudio instrument bank.

### 3. Choose a client

#### Codex

Install the [Codex CLI](https://developers.openai.com/codex/cli/) if you need Terminal commands. The CLI and desktop app can use [personal skills](https://developers.openai.com/codex/skills/). These links point to this checkout. Keep it in place. The loop skips existing names in either supported directory.

```sh
mkdir -p "$HOME/.agents/skills"
for spec in "$PWD"/skills/*/SKILL.md; do
  dir=${spec%/SKILL.md}
  name=${dir##*/}
  dest="$HOME/.agents/skills/$name"
  legacy="$HOME/.codex/skills/$name"
  if [ -e "$dest" ] || [ -L "$dest" ] || [ -e "$legacy" ] || [ -L "$legacy" ]; then
    echo "Already present, check source: $name"
  else
    ln -s "$dir" "$dest"
  fi
done
python3.12 tests/check.py skills installed media
```

If verification names a conflicting link, inspect it with `ls -ld` before deciding which checkout to keep. Restart Codex and open a new thread in this repository. [AGENTS.md](../AGENTS.md) routes film requests to the director. In another workspace, invoke `$cinematic-travel-director` directly.

**Optional Resolve connection.** Open Resolve with a project and timeline. Register its local server once using [Codex MCP](https://developers.openai.com/codex/mcp/). The example uses the tested macOS path. Substitute your actual executable if necessary.

```sh
server="/Applications/DaVinci Resolve Studio.app/Contents/Applications/ResolveMCP"
if [ ! -x "$server" ]; then
  echo "ResolveMCP unavailable. Skip live control."
else
  if ! codex mcp get davinci_resolve >/dev/null 2>&1; then
    codex mcp add davinci_resolve -- "$server"
  fi
  codex mcp get davinci_resolve
fi
```

Check the path and enabled state. Restart Codex and [verify the live session](#verify-the-live-session).

#### Claude Desktop

1. Start a new chat. Attach or paste [the director](../skills/cinematic-travel-director/SKILL.md) and the relevant specialist’s `SKILL.md` from [skills](../skills/). Use the [manual handoff](#manual-handoff) below. Attach referenced files only when needed. A Resolve connection alone does not give Claude access to the repository.
2. For live access, confirm the executable in the Codex example exists. Follow the [local MCP configuration guide](https://modelcontextprotocol.io/docs/2026-07-28/develop/build-server). On macOS, back up `~/Library/Application Support/Claude/claude_desktop_config.json` if present. Merge the **davinci_resolve** entry into the existing **mcpServers** object. Preserve other settings. For a new file use the complete example.
3. Fully quit and reopen Claude Desktop. Check that the tools appear and [verify the live session](#verify-the-live-session). If local servers are unavailable or restricted, use the manual handoff. See [Claude Desktop local server support](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop).

```json
{
  "mcpServers": {
    "davinci_resolve": {
      "command": "/Applications/DaVinci Resolve Studio.app/Contents/Applications/ResolveMCP",
      "args": []
    }
  }
}
```

#### Other AI clients

- **[Cursor](https://cursor.com/docs/context/mcp)** — Merge the same server entry into `~/.cursor/mcp.json` for the local editor. Open the repo and point the agent at the director file.
- **[VS Code with Copilot](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)** — In the Copilot session, open **Chat: Open Customizations → MCP Servers → Add Server**. Choose local stdio, name it `davinci_resolve`, enter the executable above as a single command path with no arguments and select a personal destination.
- **Other local clients** — Use the client’s own configuration format for a local stdio process. If it only supports remote URLs, skip MCP. Keep Resolve local.
- **Chat-only clients** — Paste the instructions and an authorized shot list with timecodes and sound notes. Ask for an edit plan. A chat without media or tools cannot inspect the footage or change Resolve.

#### Manual handoff

The `cinegabai.py PROJECT run` command always launches Codex. Skip it in other clients. With another client, use `start`, `next` and `record` yourself if you want a journal. These commands need no AI account. Use a fresh slug for each new brief.

```sh
python3.12 cinegabai.py coast01 start "Plan a 45-second trip film. Keep the boatman's laugh."
python3.12 cinegabai.py coast01 next
```

Share the current packet after removing private paths and notes. Give the client only the requested role files and evidence. After reviewing the result, use `python3.12 cinegabai.py PROJECT record CHECKPOINT PHASE "verified evidence"` with values from the packet, then request the next packet. Planning stops before editing.

> Use the CineGabAI director instructions and supplied shot notes. Propose three openings for a 45-second film, each with a source timecode, a sound cue and a distinct payoff. Recommend one. Flag missing evidence. Plan only. Do not run Codex or change Resolve.

### Verify the live session

Use one connected editor at a time. Resolve tools can modify projects. Review tool calls and keep the timeline still for this check.

> Read only. Call `get_resolve_status`, then use read-only project and timeline getters through `run_script`. Report the current project, timeline, frame rate and playhead. Stop if either tool is unavailable. Do not change pages, move the playhead, edit or render.

Compare with the open timeline. If anything differs, stop and check the executable path, client permissions and open project. For edits, authorize a separate project explicitly. The additional `resolve-post-production` skill is outside this repository. Without its recovery checks, keep live grading advisory.

## Verification

```sh
python3.12 tests/check.py skills media
node tests/bridge.mjs
```

Expect 21 skill contracts, six cut checks, synthetic media checks and a simulated bridge test. The bridge test does not contact Resolve. The [live check](#verify-the-live-session) is separate. For the full test suite, continue below.

**Tested scope.** On macOS, Codex CLI 0.157.0 loaded all 16 skills from a clean public clone. Resolve Studio 21.2.1 returned matching timeline snapshots through MCP. This checks read access only. The Claude Desktop JSON example was tested by launching its command directly. Claude Desktop, Cursor and VS Code chats were not tested.

## Free local optimization

The installed director now routes through [local handoffs](../skills/cinematic-travel-director/scripts/workflow.md) and [compact Resolve reads](../skills/cinematic-travel-director/scripts/mcp.md). The existing Swift sampler remains available. No new paid services, credentials or companion models are required.

On a fresh machine install uv, Python 3.12, Swift and Node.js. From this checkout run the following once with network access for free Python wheels and OpenAI's public tokenizer vocabulary. No footage is required at setup.

```sh
S=skills/cinematic-travel-director/scripts
uv run --python 3.12 "$S/travel.py" setup
uv run --python 3.12 --with av==19.1.0 --with numpy==2.6.0 --with pillow==13.0.0 --with tiktoken==0.14.0 python -c 'import av,numpy,PIL,tiktoken'
```

Use offline commands afterward. The helpers operate locally. Sharing previews or text with an AI client may send them to its provider and consume model usage. Keep only authorized material in the workflow.

```sh
travel_python() {
  uv run --offline --python 3.12 --with av==19.1.0 --with numpy==2.6.0 --with pillow==13.0.0 --with tiktoken==0.14.0 python "$@"
}
travel_python -m unittest discover -s tests -p 'test_*.py'
python3.12 tests/check.py skills media
node tests/bridge.mjs
```

Keep project data in a private directory outside source media and version control. Scans rehash files and reuse matching previews. Old versions of notes, thumbnails and decisions can remain on disk. They are private working data. A project cache should never be the only copy of important creative notes.

### Usage monitoring

For current-thread counters, run `python3 "$S/meter.py" "$P/usage" start` inside Codex with P set to the private project directory. Repeat after each phase, replacing start with the completed phase. The meter reads only the current local rollout, records counts and labels, and depends on the host reporting cumulative usage. Cached input is part of input. Uncached input is the difference. Turn boundaries may lag. Concurrent activity in the same thread can affect a delta. Separate agent sessions are excluded.

## Cinematic effects

The [effects director](../skills/cinematic-effects-director/SKILL.md) joins the travel workflow after assembly and before picture lock. Ask it directly for a single shot or let the director call it during a full edit.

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

The [two optional assets and research notes](effects.md) include limitations, compatibility and verification. They are kept inside the skill. No Resolve library changes are required to use the planning workflow.

## Cinematic look director

For grading, follow the [camera and scope workflow](../skills/resolve-colorist/references/pipeline.md). Use the offline Python environment above for profile detection and render checks. Compare matched video-range SDR Rec.709 proofs with the same timing, crop and display transform. Record [subject references](../skills/resolve-colorist/references/grade.md#subject-exposure-and-shot-matching) and [tonal intent](../skills/resolve-colorist/references/tonal.md) before applying a look.

The release excludes personal Resolve stills, timelines, LUTs and presets. Automatic transforms require verified local assets. Without those assets, use manual setup and offline proof checks. Live work still requires the separate resolve-post-production skill and authorization.

The [look director](../skills/cinematic-look-director/SKILL.md) coordinates palette selection with the colorist, effects director and blind reviewer. It adds an optional look phase to the existing local handoff. Use it after technical balance and before final delivery.

> $cinematic-look-director Compare tropical and natural treatments for a beach reunion. Keep the first smile natural, preserve detail in bright water and hold any shots with unknown encoding. Planning only.

The following local commands require Python 3.9 or later. Choose a new output path. Building a file does not install it or change a project.

```sh
LOOK=skills/cinematic-look-director/scripts/looks.py
python3 "$LOOK" list
python3 "$LOOK" show tropical
python3 "$LOOK" build tropical "$HOME/Movies/MyTropicalPreview"
```

See [pipeline and match input](../skills/cinematic-look-director/references/pipeline.md) and [application and review](../skills/cinematic-look-director/references/acceptance.md). These are creative SDR transforms. Confirm a bounded Rec.709 gamma 2.4 stage first. Retain the original media and installed LUT paths when reopening QA projects.

## Music-led edits

The [music supervisor](../skills/music-supervisor/SKILL.md) spots an authorized recording or briefs the [composer](../skills/cinematic-composer/SKILL.md) on an original cue. A title or artist reference guides the palette. Supply the actual licensed recording for song-specific edits. Keep score, Foley, atmosphere, transitions and location stems separate. For the free offline Mac path see [render instructions](../skills/cinematic-composer/references/render.md). No existing song is bundled.

> $music-supervisor Map my supplied song to this timeline. Keep the vocal clear and save the chorus for the river reveal.

> $cinematic-composer Write a new dream-pop cue over my locked cut. Leave the laugh exposed and return with a wider arrangement.

## Typography

Rerun the installer to link the new skill. Enable offline media analysis and run `./cinegabai type fonts`. Restart the client. For manual clients include the [typography skill](../skills/cinematic-typography-director/SKILL.md) and the [workflow](typography.md). Resolve is needed for editing and playback of Fusion graphs only.

## Reference analysis

For v1.2.0, rerun the installer to link the additional [Reference Scout](scout.md) skill. Restart your client and check with `./cinegabai doctor --client codex` for Codex. For Claude Desktop or other manual workflows include the scout skill when sharing a link. Browser access depends on the client.

Enable the optional media analysis packages in `./install.sh`, then run `./cinegabai ref --help`. The same commands work from a terminal for any client. If a client cannot run shell commands, share only the relevant result. [Set a private library and test your first reference](../skills/cinematic-travel-director/scripts/reference.md).

For cue-sheet preparation, timing modes, protected offsets and stem verification follow [Music-driven editing](music.md).

Use the same offline media environment for [sound design and role stems](sound-design.md). Start new sound comparisons with --editorial --sound-design.

## Editable transition planning

Use the existing media environment with NumPy and PyAV. Run `travel_python transitions.py --help` from the checkout. Follow [Editable transitions](transitions.md) for cue inputs, sound roles, FCPXML and independent proof controls. Planning and file checks work with Resolve paused.

## Color consistency checks

Use the existing media environment with PyAV, Pillow and NumPy. Follow [editorial color consistency](color-controller.md#editorial-color-consistency) for the locked inventory, matched reference, transition controls, reviewed skin samples and delivery checks. No Resolve connection is required for file comparisons.

## Upgrade to v1.6.0

On a clean main checkout run `git pull --ff-only` and `./install.sh`. Choose media analysis for offline camera checks. Restart the client and run `./cinegabai doctor`. Check the [camera command](camera-intelligence.md) in the media environment and try `./cinegabai type scramble WONDER 30 0.113` for a per-letter timing plan.
