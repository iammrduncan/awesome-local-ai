# Contributing

Suggestions are welcome: open an issue with the link, or send a pull request.

## How the list works

`README.md`, `papers/README.md` and `papers/learning.md` are generated. The entries live in YAML
under [`data/`](data/), one file per category, and [`scripts/awesome.py`](scripts/awesome.py)
renders them. Every section is sorted by a number anyone can check: GitHub stars for projects,
citation counts for papers. Nobody hand-ranks entries, and a pull request never needs to reorder
anything.

## Adding an entry

1. Find the category file in [`data/list/`](data/list/), [`data/papers/`](data/papers/) or
   [`data/learning/`](data/learning/).
   [The category guide](.agents/skills/awesome-curator/reference/categories.md) says what goes where.
2. Add your entry anywhere in that file's `items` (or in the right `sections` block). The fields
   are in [`data/SCHEMA.md`](data/SCHEMA.md). A project entry looks like this:

   ```yaml
   - name: llama.cpp
     repo: ggml-org/llama.cpp
     description: C/C++ inference for GGUF models on CPUs and most GPUs, with an OpenAI-compatible server.
     strengths: Widest hardware support; many quant types; partial and per-tensor CPU offload.
     hardware: [nvidia, amd, intel, apple, cpu, vulkan]
   ```

   and a paper like this:

   ```yaml
   - title: "FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness"
     arxiv: "2205.14135"
     note: Tiles attention to avoid writing the attention matrix to GPU memory; the basis of most attention kernels.
     code: Dao-AILab/flash-attention
   ```

3. Run the checks and rebuild:

   ```bash
   pip install pyyaml
   python3 scripts/awesome.py refresh --missing-only   # needs a GitHub token: gh auth login, or GITHUB_TOKEN
   python3 scripts/awesome.py check
   python3 scripts/awesome.py build
   ```

   If you cannot run them, send the YAML change alone and say so; a maintainer will rebuild.

## What gets in

- It runs on hardware you control, or exists to serve models that do. Hosted-only services are out,
  except leaderboards and community sites.
- The upstream project, not a fork, mirror or thin wrapper.
- Maintained (activity in the last 18 months), or still the reference for its niche.
- Around 300 stars or more for repositories, unless it is new and clearly important.
- Papers are on arXiv and are about building, running, shrinking, speeding up or measuring models.
- Descriptions are one factual sentence, 25 words or fewer, with no marketing adjectives.

Entries that were considered and declined are recorded in [`data/rejected.yml`](data/rejected.yml)
with the reason. If the reason no longer holds, say so in your pull request.

## Numbers

`data/stats.json` holds the star counts, likes and citations. A weekly GitHub Action refreshes it and
rebuilds the pages, so you do not need to update numbers in a pull request. Citation counts come
from Semantic Scholar, with OpenAlex as the fallback; set `S2_API_KEY` to avoid Semantic Scholar's
shared rate limit.

## Using an agent

The repository ships a skill, [`awesome-curator`](.agents/skills/awesome-curator/SKILL.md), for coding
agents (Claude Code reads it through `.claude/skills/`, others through `.agents/skills/`). Ask the
agent to "find new inference engines for the list" or "add this paper", and it will search, vet,
edit the YAML and rebuild using the same rules as above.
