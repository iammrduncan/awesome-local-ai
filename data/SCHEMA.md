# Data schema

The YAML files in this folder are the source of truth. `README.md` and the files in `papers/`
are generated from them by `python3 scripts/awesome.py build`. Do not edit the generated
Markdown by hand: the next build overwrites it.

| Folder | Renders to | Entries are | Ordered by |
| --- | --- | --- | --- |
| `data/list/` | `README.md` | projects, guides and sites | GitHub stars, then Hugging Face likes, then name |
| `data/papers/` | `papers/README.md` | arXiv papers | citation count, then Hugging Face upvotes, then year |
| `data/learning/` | `papers/learning.md` | books, courses, blogs, lectures | GitHub stars, then name |

Files render in file-name order, so each file name starts with a two-digit number.
`data/stats.json` holds the fetched numbers. `scripts/awesome.py refresh` writes it. Do not
edit it by hand.

## Category file

One file is one category (one `##` heading). A category has `items`, or `sections`
(each a `###` heading with its own `items`), not both.

```yaml
id: inference-engines            # anchor slug: lowercase, hyphens
title: Inference Engines         # heading text
description: >-                  # one or two sentences under the heading
  Software that loads weights and runs the forward pass.
intro: |                         # optional Markdown printed after the description
  | If you have | Start with |
  | --- | --- |
  | One consumer GPU | llama.cpp |
layout: table                    # optional: render items as a comparison table (list pages only)
sections:
  - title: General Purpose
    description: Optional sentence.
    items:
      - name: llama.cpp
        repo: ggml-org/llama.cpp
        description: C/C++ inference for GGUF models on almost any hardware.
        strengths: Widest hardware support, fast quant formats, OpenAI-compatible server.
        hardware: [nvidia, amd, apple, intel, cpu, vulkan]
```

## List item (`data/list/`)

| Field | Required | Meaning |
| --- | --- | --- |
| `name` | yes | Display name. |
| `repo` | no | GitHub `owner/name`, exactly as GitHub spells it now. Supplies the star count. |
| `url` | if no `repo` | Link target. Defaults to `https://github.com/<repo>`. Set it when the project's home is a site or docs page and the repo only supplies stars. |
| `hf` | no | Hugging Face id for a likes count: `spaces/<owner>/<name>`, `datasets/<owner>/<name>` or `<owner>/<model>`. |
| `description` | yes | One sentence, 25 words or fewer, ends with a period. Says what it is and what it does. |
| `strengths` | no | What it is best at, compared with its neighbours. Use it in engine and runner categories. |
| `hardware` | no | List from: `nvidia`, `amd`, `intel`, `apple`, `cpu`, `vulkan`, `mobile`, `browser`, `npu`, `tpu`. |
| `closed` | no | `true` when the software is not open source (free or paid). |
| `note` | no | Short caveat rendered in italics, such as "Archived; kept for reference." |

## Paper item (`data/papers/`)

| Field | Required | Meaning |
| --- | --- | --- |
| `title` | yes | The paper title as arXiv prints it. `check --online` compares them. |
| `arxiv` | yes | arXiv id as a quoted string, such as `"2205.14135"`. No version suffix. |
| `note` | yes | One sentence: what it shows and why it matters for running models locally or efficiently. |
| `code` | no | GitHub `owner/name` of the official code. |
| `year` | no | Filled from arXiv at refresh; set it only to override. |

## Learning item (`data/learning/`)

Same fields as a list item, plus `kind` (`book`, `course`, `blog`, `lecture`, `video`, `repo`,
`docs`) and an optional `author`.

## Rules for every entry

- A project appears once in `data/list/`, in the category a reader would look in first.
- Link to the canonical home: the upstream repo, not a fork or mirror, and not a tracking URL.
- Descriptions are your own words. No "blazing", "powerful", "revolutionary", "seamless",
  "cutting-edge", "state-of-the-art" or emoji. Say what it does and what it runs on.
- Archived or abandoned projects (no commit in 18 months) stay out unless they are still the
  reference for something. Then they carry a `note`.
