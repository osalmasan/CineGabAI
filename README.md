# CineGabAI

![CineGabAI compass and wordmark over the coast at dusk](brand/CineGabAI.png)

**Turn your travel footage into a story you want to watch again.** CineGabAI helps you choose the opening, cut to music, shape the color and keep the sounds that take you back.

**v1.6.0** · **21 filmmaking skills** · **10 built-in looks + 1 optional learned style** · **macOS** · **Free for personal, noncommercial use**

[Quick start](#getting-started) · [Choose your AI client](#choose-your-client) · [First film](#your-first-film) · [Check setup](#diagnostics) · [Prompts](docs/prompts.md)

[Production automation](docs/production.md) covers intake, offline checks, revision recovery and delivery targets.

**New in v1.6.0** · [Identify cameras and verify color profiles](docs/camera-intelligence.md) before grading. Check [Resolve edition support](docs/resolve-editions.md), plan an editable [text scramble](skills/cinematic-typography-director/effects.md#letter-lock) and [verify the exported file](docs/av-review.md#verify-final-playback).

[Scope and curve intelligence](docs/grading-intelligence.md) covers seven native curves. Each shot needs a reason to preserve or adjust it. Confirm Linear Gamma with a paired render before accepting Gain.

## Getting started

**Start with a Mac and Git.** If `git --version` fails, run `xcode-select --install` and complete Apple's setup. The launcher needs Python 3.12. Bring [Python 3.12](https://www.python.org/downloads/macos/), [uv](https://docs.astral.sh/uv/getting-started/installation/) or [Homebrew](https://brew.sh/). When Python is missing, the launcher can offer to install uv through Homebrew and download Python through uv.

Open Terminal and use an unused destination. If you already cloned the repo, run just `./install.sh` from its root.

```sh
git clone -b main https://github.com/osalmasan/CineGabAI.git "$HOME/CineGabAI"
cd "$HOME/CineGabAI"
./install.sh
```

**First time?** Choose **7 · Local only** and **1 · Essential**. The wizard runs a short fictional film through the planning journal and specialist queue, then offers to save a first project. Leave the footage folder blank to practice. No Resolve, AI account or real footage is needed.

### Choose an installation profile

| Profile | Good for | What the wizard offers |
|---|---|---|
| **1 · Essential** | Planning, skills and offline coordination | Verifies 21 skills, exercises three review slots and offers the guided project. No additional packages after Python setup. |
| **2 · Full Cinematic** | Footage analysis, references and motion graphics | Offers media packages, FFmpeg, Node.js, Chrome, HyperFrames, yt-dlp and eligible MLX vision setup. Approve each download separately. |
| **3 · Custom** | Existing setups or limited disk space | Pick component groups individually. Rerun to add tools later. |

### Resolve Free, Studio and Portable

Run `./cinegabai doctor` after installation. Start a new project with `./cinegabai harbor start "Travel short" --edition portable` or update an existing journal with `./cinegabai harbor edition free`. Auto selects from the installed edition. Studio requires a Studio host for paid tools. Portable checks for known Studio dependencies when authoring on Studio. See [edition detection and fallback options](docs/resolve-editions.md).

The wizard reports Mac architecture, RAM and free space. It suggests optional Qwen3-VL 4B on Apple silicon with at least 16 GiB RAM and 5 GiB free. This is a conservative recommendation. Keep extra room for footage and renders. Standard analysis works without model weights.

| Component | Setup route |
|---|---|
| Local media and zero-library sound | Choose media analysis. uv installs Python packages and caches the tokenizer. |
| [Video sampling](docs/scout.md#sample-a-video-with-yt-dlp) | Choose reference sampling, FFmpeg and Node.js. Use only permitted media. |
| [HyperFrames](docs/hyperframes.md) | Choose media analysis, FFmpeg, Node.js and HyperFrames. Homebrew can supply Chrome. |
| [Local vision](docs/scout.md#label-footage-with-local-qwen) | Choose media analysis and local vision. Model verification is available separately. |
| [Earshot and Real SFX](docs/library-sfx.md) | Separate optional installation after reviewing third-party terms. |
| AI clients, Resolve and Swift tools | Install separately when needed. The wizard can link skills and register an existing supported MCP bridge with permission. |

Keep the checkout in place for skill links. Registration never launches Resolve. The local walkthrough makes no paid calls. AI sessions use your client's allowance.

## Choose your client

| Client | Wizard option | After setup |
|---|---|---|
| [Codex](docs/setup.md#codex) | **1** · Link skills and optionally register Resolve via Codex CLI | Restart Codex. Open the repo and address CineGabAI by name. Full journal workflow. |
| [Claude Desktop](docs/setup.md#claude-desktop) | **2** · Optional local MCP registration | Reopen Claude. Share the director instructions and your brief manually. |
| [Claude Code](docs/setup.md#manual-handoff) | **3** · Manual handoff | Open the checkout and ask it to read the director and requested role files. |
| [Cursor](docs/setup.md#other-ai-clients) | **4** · Optional local MCP registration | Open the repo and point the assistant to the director file. |
| [VS Code and other clients](docs/setup.md#other-ai-clients) | **5–6** · Manual setup | Use local stdio if supported, or paste approved shot notes and instructions. |
| Local only | **7** · No client changes | Use sample treatments, the journal, analysis helpers and tests. |

Only `run` launches Codex. Registering MCP gives a client access to Resolve tools, not automatic access to skill files. Review settings before granting access. Share only authorized material with AI providers.

## Resume a color grade

Run `./cinegabai coast color status` with your project slug to see the next shot, completed checks and blockers. The [Color Pipeline Controller](docs/color-controller.md) checks exposure and white balance before creative grading, compares each lighting group against its anchor and requires independent QC and full-sequence playback before finishing. It works with local evidence and leaves the editor untouched.

Exposure checks default to the [RGB16 Exposure Guide](docs/color-controller.md#check-exposure-offline) before and after styling. Try “Check exposure on each shot. Protect the sky, compare the subject with the lighting anchor, and keep intentional shadows.” Use `./cinegabai coast color check frame.json` for a single saved frame. No live Resolve session is required.

## Keep several sessions in sync

CineGabAI automatically queues findings and delegates up to three independent offline reviews across participating sessions. Try “My highlights clip, the title feels generic and the soundtrack needs space. Leave Resolve alone.” Say “work solo” to opt out. Native subagents require an active supported client. Other clients can review sequentially. Run `./cinegabai queue status` to see owners, priorities and blockers. The [shared local queue](docs/queue.md) coordinates offline workers and reserves Resolve for one participating operator across projects.

## Design a title from a reference

[Fusion Director](skills/cinematic-fusion-director/SKILL.md) builds 14 editable transition graphs from aligned image sequences. Use `./cinegabai fusion --help` for frozen cutouts, subject flicker, speed ramps, synchronized tile wipes and vertical strip reveals. Try “Design a native Fusion triptych from the airport, street and skyline clips. Show the center reveal and keep my timeline untouched.” Verify the generated settings in a scratch composition before use.

[HyperFrames effects](docs/hyperframes.md) builds 14 transitions and 10 overlay recipes locally. Study a reference wipe, animate a route, protect people from flares and compare against clean cuts. [Advanced workflow](docs/hyperframes.md#advanced-workflow) covers Metal, Vision and transition preferences.

[Typography Director](docs/typography.md) studies authorized clips, finds installed font pairs and builds editable Fusion Text+ titles. Compare ten styles, try twelve manual effects and check rendered lettering against a clean control.

> Study the lettering in my two reference clips. Show me a gold serif, a split bold title and a staggered italic pairing. Keep the original edit untouched.

**[Find B-roll locally](docs/broll.md)**. Search your footage in plain English, exclude shots already in the edit, compare source ranges and audition selections in a separate Resolve project. Explicit choices personalize future results.

**[Nominate shots for a sequence](docs/broll.md#nominate-shots)**. Link a private footage library, rank cutaways against the brief, check coverage gaps and audition checked ranges in a new Resolve project. Explicit choices guide the next shortlist.

Use the [default scene pass](docs/broll.md#default-scene-pass) for checked shots. Give each insert a purpose, adapt five-shot coverage, protect emotional beats, compare holds, inserts and replacements in Rule of Six order, audition approved location sound and verify visual callbacks.

## Learn from an edit you love

[Browse the Learned Style Library and copy prompts](docs/learned-styles.md). Try “CineGabAI, apply Tropical.” This includes cinematic depth, natural skin protection and automatic per-shot mask selection. Editor access remains separate.

[Study a color grading style](docs/style-learner.md) from multiple local references or aligned before-and-after pairs. Compare a matched shot with a proposed grade offline and export separate tone and color LUTs.

> CineGabAI, study the recurring palette in my daylight references and preview it on my balanced coastline clip. Leave Resolve untouched.

**[Cut around the action](docs/scout.md#cut-around-the-action)**. Try `--temporal` in a second director draft to give gestures room to finish, connect recurring subjects and look for a pause after movement. Optional local feedback lets you carry blind preferences into future drafts.

**[Label footage with Qwen3-VL](docs/scout.md#label-footage-with-local-qwen)**. On Apple silicon, add `--qwen` for visual labels. [Try one directing control](docs/scout.md#try-one-directing-control) with `--craft-only` or combine them with `--craft` on a separate draft. CineGabAI directs both versions.

**[Independent audiovisual critic](docs/av-review.md#independent-audiovisual-critic)**. Stereo review uses one local visual model (Qwen3-VL by default), signal analysis and a separate reviewer. Install media analysis and local vision for this step. No model download occurs during review.

**Use source-aware grading review.** Update the whole checkout to a revision containing [grade_evidence.py](grade_evidence.py). The [critic skill](skills/cinematic-critic/SKILL.md) guides the reviewer and the Python code measures the footage. Existing Codex links follow the checkout. Verify them with `./cinegabai doctor --client codex`, restart the client and start a new thread. For a new installation, use the installer above with media analysis and local vision. Manual clients should reload the updated skill and [review guide](docs/av-review.md#source-to-render-color).

At the stereo review phase, give the director your rendered proof and a frame-aligned reference with the grade under review bypassed. For example, “Compare A.mov against reference-A.mov with the independent critic. Check cheek color against nearby pixels, white-balance drift and exposure steps. Separate technical confidence from intent.” The [command-line workflow](docs/av-review.md#source-to-render-color) uses one `--color-source` per proof. Check for `measurements.source_color.cheeks` and `changes` in the new packet. A proof alone still supports render-only review.

**[Compare visual connections and review motion](docs/scout.md#compare-visual-connections-and-review-motion)**. Look for a visual thread across shots, then check every frame of each silent proof for motion problems.

**[Outline a story before editing](docs/scout.md#outline-a-story-before-editing)**. Ask CineGabAI to compare what opens the scene, what changes and which shot earns the ending. Choose a direction before it renders.

> CineGabAI, outline my night market sequence. Start with a detail and find a payoff. Show where the footage fails to connect. Hold off on rendering.

**[Direct a short scene](docs/scout.md#direct-a-short-scene)** from 3–12 selects. Set a duration, compare a reveal with a return to the opening image when the footage allows, and check the ending for an interrupted gesture or a blocked view.

**[Compare emotional edits](docs/scout.md#compare-emotional-edits)** of the same moment. Try wonder, warmth or nostalgia, watch the original alongside the alternatives and choose the ending that feels right.

**[Build a four-shot scene](docs/scout.md#build-a-four-shot-story)** from a reference and local selects. Choose discovery, journey or encounter. Review the shot order, suggested connections and missing beats in a silent draft.

**[Learn a transition from video](docs/scout.md#autonomous-visual-learning)** with `./cinegabai ref learn example.mp4`. Compare cuts, dissolves, dips through black, center openings and staggered panels on your footage. [Editorial review](docs/scout.md#editorial-review) checks eye trace, motion continuity, composition and face seams before you choose.

[Reference Scout](docs/scout.md) remembers social video cues, guides a browser-capable agent through visible playback and suggests shot pairs from your footage. For permitted downloads, [sample eight seconds with yt-dlp](docs/scout.md#sample-a-video-with-yt-dlp) and inspect the cut frame by frame.

> CineGabAI, study the transition at 0:06 in my local reference. Show me the frames, then find three different pairs in my travel folder. Explain which one deserves the effect. Keep this analysis only.

[Reference intelligence](skills/cinematic-travel-director/scripts/reference.md) can bookmark social links, inspect local videos frame by frame and rank your shots offline. Bring an authorized file for precise timing.

## One journey, three cuts

A rope hits the deck. Two friends lean into the spray. The last boat leaves an empty pier. Where would you begin?

| Cut | First shot | Sound and rhythm | Payoff |
|---|---|---|---|
| **Closer** | A hand grips the rope | Hear the laugh off camera. Hold a beat before showing faces. | The place comes into view through the friendship. |
| **Heat** | The rope snaps tight | Cut on impact to the spray. Save the widest shot for the beat. | A burst of speed opens into space. |
| **Afterlight** | The empty pier at dusk | Bring the laugh in over still water, then cut back to the boat. | The same pier feels different when we return. |

These are fictional shot notes. Try them with `./cinegabai demo`. No account, footage or Resolve session needed.

## What you can make

| From the first idea to delivery | What CineGabAI helps you do |
|---|---|
| [Find the story](skills/cinematic-travel-director/SKILL.md) | Compare three treatments, identify the decisive moment and build a timecoded shortlist. Reuse earlier notes and cached previews. |
| [Edit for motion](skills/resolve-timeline-editor/SKILL.md) | Check source ranges, continuity and pacing. Compare a clean cut with [motivated transitions and speed changes](docs/effects.md). |
| [Check exposure and match shots](skills/resolve-colorist/SKILL.md) | Compare subject brightness across cuts, flag lost detail and check whether a look preserves deliberate lighting. See the [tonal review guide](skills/resolve-colorist/references/tonal.md). |
| [Shape the color](skills/cinematic-look-director/SKILL.md) | Choose among ten looks, test a neutral alternative and protect skin tones, highlights and shot matching. |
| [Build the soundtrack](skills/cinematic-sound-designer/SKILL.md) | Spot a cleared track or [compose an original cue](skills/cinematic-composer/SKILL.md). [Search your own SFX first](docs/library-sfx.md). Real SFX and Earshot help spot cues, audition sounds and compare editable stems offline. |
| [Review and learn](docs/av-review.md) | Inspect picture and sound timing, compare alternate edits blind and remember your explicit A/B choices across projects. |
| [Deliver safely](skills/delivery-supervisor/SKILL.md) | Work in a separate project when authorized, verify exports and keep your own opening, ending and credits. No agent branding on the film. |


**No sound packs?** [Start with camera audio](docs/zero-sfx.md), use 12 built-in procedural effects and optionally discover credited recordings from Freesound and Wikimedia Commons.

## Your first film

```sh
./cinegabai first
```

1. Choose a new project ID, such as `island01`. Enter an existing footage folder or leave it blank for the fictional sample.
2. Pick a duration and a direction. Name one moment to protect. Review the brief before saving.
3. Open `~/Movies/TravelAgent/island01/start-here.md` for your handoff. Use `./cinegabai island01 next` to see the current phase. Substitute your own ID.

**Try this in Codex** after creating the journal, or use the [manual handoff](docs/setup.md#manual-handoff) with another client.

> CineGabAI, resume island01. Give me three possible openings, each with a timecode, a sound cue and a different emotional payoff. Tell me which shot should run past the beat. Plan only.

The wizard saves a **plan**, without scanning media, calling a model or changing Resolve. The film remains in planning scope. To authorize an edit later, use a **new** ID and the [separate-project workflow](docs/agent.md). Keep original footage and backups outside the checkout.

## Resolve memory watchdog

On macOS, run `./cinegabai memory` for a read-only check or `./cinegabai memory --watch` for five-second samples. Neither command opens Resolve. The [watchdog limits and recovery steps](docs/resolve-iteration.md#memory-watchdog) apply automatically to guarded Resolve work.

## Diagnostics

Run these offline. The smoke test uses a disposable journal and database. Doctor also checks the shared queue read-only when present. Neither command starts an AI session.

```sh
./cinegabai smoke
./cinegabai doctor
./cinegabai doctor --client codex
```

- **Local** checks skill files, routes, optional programs and cached analysis. Missing optional tools leave planning available.
- **Client** checks Codex links and optional server settings. Use `--client claude` or `--client cursor` for their JSON entries. A matching config still needs a [test from the actual client](docs/setup.md#verify-the-live-session).
- **Optional model check** with `./cinegabai doctor --verify-model` hashes installed Qwen weights offline.
- **Native subagents** require a supported active client. The smoke test checks packet routing and capacity. Confirm actual delegation with the [client exercise](docs/setup.md#verify-your-client).
- **Live** with `./cinegabai doctor --live` runs the local ResolveMCP executable and reads the project, timeline, frame rate and playhead. Open a timeline first. If auto-detection misses the server, set `CINEGABAI_MCP` to the absolute path of the trusted executable. Keep diagnostic output private.

Tested with an existing Resolve Studio 21.2.1 installation on macOS. Resolve Free live control is unverified. Without a bridge, use planning mode. Live grade changes also require the separate `resolve-post-production` safety skill.

[Manual installation and troubleshooting](docs/setup.md) · [Offline tests](docs/setup.md#free-local-optimization) · [Music-led editing](docs/setup.md#music-led-edits) · [Visual identity](brand/README.md)

[Adaptive revisions](docs/adaptive-workflow.md) connects the edit journal to batch planning, source analysis reuse, native tracking fallback, selective verification and recovery. Use [native effect verification](docs/adaptive-workflow.md#verify-native-effects) for overlapping animation, tracking, retiming and audio changes. Run `python3.12 cinegabai.py SLUG performance` for the local dashboard.

[Adaptive isolation](docs/adaptive-isolation.md) uses ShotProbe for single-pass shot analysis and guarded reuse of unchanged diagnostics. It checks tracked windows for drift and spill, switches to an editable local Magic Mask version when needed and checks the result.

[Fast Resolve iterations](docs/resolve-iteration.md) covers batched Fusion adjustments, adaptive draft previews, range checks, recovery and full delivery verification. Prefer tracked Power Windows for local corrections. Magic Mask helpers now require explicit `complex_edge=True`.

[Editable tracking and rotoscoping](skills/cinematic-effects-director/references/tracking.md) covers seeded Magic Mask, plane and point solves, corrective polygons and render checks. Offline helpers in `roto.py` require NumPy and opencv-python. Resolve adapters run in the live scripting context.

## Free for personal use

CineGabAI is source-available under the [Personal Use License 1.0](LICENSE). Individuals may study and privately modify the software, make personal films and share them without monetization. Your footage and original work remain yours. No credit is required.

Paid client work, creator monetization, sponsored work, organizational use, resale and commercial hosting require [separate written permission](COMMERCIAL-LICENSE.md). Use of the logo and artwork is covered separately by the [brand license](BRAND-LICENSE.md).

[Trademark policy](TRADEMARK.md) · [Notices](NOTICE) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
