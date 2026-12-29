# Read only the travel bins

Run in this scripts directory with the installed local DaVinciResolveScript bridge. Confirm the active project's GetUniqueId() against the brief. Keep the media pool stationary. Use a new private destination outside media. Skip lookup when exact names are known.

```sh
python3.12 discovery.py "$PROJECT_ID" lookup "$TERM" --offset 0
python3.12 discovery.py "$PROJECT_ID" scan "$NEW_DIRECTORY" "$BIN_A" "$BIN_B"
```

Lookup pages contain up to 20 bin names. For an unknown scope use an empty term and advance by returned count until total. Scan reads direct clips only. Include each intended child bin explicitly. Ambiguous or missing names stop capture. Never assume an empty parent means empty descendants.

Return the counts once. Keep scope.json, issues.json and raw.json local. Read raw.json programmatically as sorted [bin, absolute path] pairs, including duplicates. Indices belong to that snapshot. Check unresolved rows, unexpected counts and unsupported formats before claiming coverage. File presence alone does not prove decodability.

Pass the same rows to the existing local sampler. Preserve full contact sheets, audio, offbeat options, warnings and action checks. Do not print paths or repeat unchanged inventory. For adaptive indexing use the existing directory workflow only on authorized roots. Recheck source identity before reusing previous edits.
