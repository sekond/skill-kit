# Claude Code-only skills

One folder per skill, `<name>/SKILL.md`. Put a skill here only when it needs something only
Claude Code understands:

- `` !`command` `` injection (live `git diff`, `gh` output, file listings)
- `context: fork`, `agent:`, `hooks:`, `paths:`, `disable-model-invocation`, `argument-hint`
- bundled scripts invoked via `${CLAUDE_SKILL_DIR}` with an `allowed-tools: Bash(...)` grant

Skills here are invoked as `/sekond-code:<name>` (or `/<name>` when nothing else uses it).
Everything else belongs in the plugin `sekond` (`../../sekond/skills/`), which must work on every surface.
