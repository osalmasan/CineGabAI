# Using CineGabAI

Complete the [Mac setup](../README.md) first. Open this repository in Codex. In the desktop app, paste the following with your own slug, footage and brief.

> CineGabAI, start a new project called island01 using cinegabai.py start with --edit. Use [folder] for a 45-second warm, music-led travel film. Choose the strongest of three stories. Protect the boatman's laugh. Use my cleared local track [path]. Make a separate Resolve project, preserve the originals, and restore my view. I authorize one independent blind reviewer. Revise if needed, then deliver local proofs with evidence and costs. Free local tools only.

For an analysis-only project omit --edit. To resume, say “CineGabAI, resume island01 from its journal.” The project scope is fixed at creation. Use a new slug for a new brief or to move from planning to an authorized build.

## Existing projects

The original `travel_agent.py` command still works. Both launchers share `~/Movies/TravelAgent`, including earlier journals, choices and preferences.

Earlier projects keep their saved files. Retired logo placement settings are ignored when a project resumes. Existing renders and Resolve timelines are unchanged.

## Terminal

From the checkout, after signing into Codex CLI, run these commands with a real source path. The run command opens an interactive Codex session. Use the desktop flow instead if you already have a session open.

```sh
python3.12 cinegabai.py island01 start --edit "Use $HOME/Movies/Trip for a 45-second film. Work in a new Resolve project and restore my view. Preserve speech. I authorize one independent critic."
python3.12 cinegabai.py island01 prefer "Favor melodic house, audible location detail and long emotional payoffs."
python3.12 cinegabai.py island01 run
```

Check progress with `python3.12 cinegabai.py island01 next`. Repeat run after an interruption. The [operating instructions](../agent.md) tell Codex to take each step and record evidence. The controller checks phase, checkpoint and review decisions. Codex handles decisions, tool calls and handoffs. Only one editor should run at a time. Normal approval settings apply. Planning scope is an instruction and routing limit, not an OS sandbox.

Project evidence lives under `~/Movies/TravelAgent/SLUG/`. The shared `preferences.json` there in the parent TravelAgent folder stores explicit preferences. The [audiovisual and taste guide](av-review.md) explains how user comparisons update a separate choices file. Edit that file to remove a preference. Journal notes stay local to that film. The [personal creative profile](av-review.md#personal-creative-profile) carries confirmed tastes, technical lessons and approved look measurements between sessions. Personal files stay outside Git. The model sees the context you give it. This uses existing Codex and Studio access. No new service or background daemon is installed.

## Resolve picture pass

Use this adapter only after explicit user approval for rendered QA inserts. Build editorial transitions with editable Resolve controls or Fusion nodes.

The optional adapter targets 30 fps, single-video-track projects with locked mixes, a trusted DRP and a matching TIMELINE-proof.mov beside it for every timeline. Save your active work before switching projects. Supply a JSON map of timeline names to lists of [record frame, proof source frame, duration, zoom]. For example `{"Trip":[[0,420,30,1.1]]}` overlays one second from frame 420 on V2. Empty lists preserve the original. Only use unique names and new destinations. Keep original media and proof files mounted. The DRP references media externally.

```sh
export PYTHONPATH="/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/Modules"
export RESOLVE_SCRIPT_LIB="/Applications/DaVinci Resolve Studio.app/Contents/Libraries/Fusion/fusionscript.so"
python3.12 resolve_pass.py --approved-insert "$ACTIVE_PROJECT_UUID" "Trip Agent 01" "$SOURCE/Trip.drp" "$PLAN" "$DEST"
travel_python tests/agent_proofs.py "$SOURCE" "$DEST" "$PLAN"
```

Set the shell variables to the verified current project ID, source directory, plan path and unused output directory. Define travel_python as in the README. The adapter imports a copy, checks V2 after reopening, renders ProRes MOVs, exports a DRP and attempts view restoration. If interrupted, consult before.json and check the actual project before retrying. Never run it concurrently with other edits. For new assemblies or other formats the agent uses the timeline editor workflow.
