# AGENTS.md

This repository is an awesome list about running AI locally. The Markdown pages are generated.

- Source of truth: YAML in `data/` (`list/`, `papers/`, `learning/`), described in `data/SCHEMA.md`.
- Generated, never edited by hand: `README.md`, `papers/README.md`, `papers/learning.md`, `data/stats.json`.
- Tool: `python3 scripts/awesome.py {refresh,build,check,find,lookup}`. Needs PyYAML and a GitHub token
  (`gh auth login` or `GITHUB_TOKEN`).
- To find, add, update or prune entries, follow the skill in `.agents/skills/awesome-curator/SKILL.md`.
- Before you finish any change to `data/`: `python3 scripts/awesome.py check` passes with no errors, and
  `python3 scripts/awesome.py build` has been run so `build --check` is clean.
- Order inside a section comes from the numbers in `data/stats.json`. Do not reorder entries by hand.
