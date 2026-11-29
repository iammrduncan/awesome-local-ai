# Where things go

## Main list (`data/list/` → `README.md`)

| File | Holds | Does not hold |
| --- | --- | --- |
| `01-recipes.yml` | Step-by-step guides, cookbooks and playbooks for running a specific model or on specific hardware; performance-tuning how-tos. | The engine itself (02), general courses (learning page). |
| `02-inference-engines.yml` | Software that executes the model: llama.cpp, vLLM, SGLang, ExLlama, MLX, TensorRT-LLM, ktransformers. Needs `strengths` and `hardware`. | Apps that bundle an engine with a model manager (03). |
| `03-runners.yml` | One-command runners and desktop apps that bundle an engine with model download and an API: Ollama, LM Studio, Jan, llamafile, KoboldCpp, LocalAI. | Pure chat front ends for someone else's server (04). |
| `04-chat-uis.yml` | Web, desktop, terminal and browser-extension chat front ends: Open WebUI, SillyTavern, LibreChat. | Coding agents (05). |
| `05-agent-harnesses.yml` | Coding agents, CLI agents, IDE assistants, computer-use agents that work with self-hosted models. | Libraries for building agents (07). |
| `06-eval-harnesses.yml` | Tools that measure quality (lm-evaluation-harness, inspect) or inference performance (GuideLLM, llama-bench). | Leaderboard websites (19), benchmark papers (papers 14). |
| `07-agent-frameworks.yml` | Agent libraries, tool calling, MCP, structured output and constrained decoding, and self-hosted visual workflow builders (Dify, Langflow, n8n). | End-user agent apps (05). |
| `08-quantization.yml` | Quantization toolkits, format converters, format specs and quant-type explainers. | Quantization papers (papers 11), pre-quantized model publishers (18). |
| `09-fine-tuning.yml` | Fine-tuning, RL post-training, from-scratch training code, dataset tools. | Fine-tuning papers (papers 13). |
| `10-rag.yml` | Local RAG apps, AI search, vector databases, embedding and reranker servers, document parsers. | OCR vision models (13). |
| `11-speech.yml` | Speech-to-text, text-to-speech, realtime voice, music and audio generation. | |
| `12-image-video.yml` | Image, video and 3D generation: UIs, engines, LoRA trainers, open image, video and 3D models. | |
| `13-multimodal.yml` | Vision-language and omni models and their local tooling, OCR VLMs, segmentation and detection models run alongside LLMs. | Document-parsing pipelines (10). |
| `14-gateways.yml` | Model swapping, routing, proxies, GPU and cluster managers. | Single-node runners (03). |
| `15-distributed.yml` | One model split across several machines or devices; multi-node serving stacks and KV-cache layers. | Single-node engines (02). |
| `16-mobile-edge.yml` | Runtimes and apps for phones, browsers, single-board computers, NPUs and microcontrollers. | |
| `17-hardware.yml` | GPU buying guides, sizing calculators, benchmark result tables, GPU monitoring tools. | Benchmark tools (06). |
| `18-models.yml` | Model hubs, the official repo of each open-weight model family, quantized-model publishers. | Fine-tunes and merges of a family, unless they are a family of their own. |
| `19-leaderboards.yml` | Leaderboard and arena websites. | The harness that produces the numbers (06). |
| `20-communities.yml` | Forums, subreddits, Discords, newsletters and blogs that follow local AI. | |
| `21-related-lists.yml` | Other maintained curated lists. | |

Tie-breakers:

- A project that is both an engine and a runner goes where its users meet it. Ollama is used as an
  app, so it is a runner; llama.cpp is used as an engine, so it is an engine.
- An engine with a strong Apple, mobile or distributed story still goes in 02 if it is a general
  engine. Use the section inside 02 for the niche.
- A model with its own inference code (most speech and video models) goes in the modality
  category (11, 12, 13), not 18.

## Papers (`data/papers/` → `papers/README.md`)

| File | Holds |
| --- | --- |
| `01-surveys.yml` | Survey papers across inference, compression, serving and small models. |
| `02-architectures.yml` | Transformer design: attention variants (MQA, GQA, MLA), norms, activations, influential model technical reports. |
| `03-moe.yml` | Mixture of experts, routing, load balancing, expert offloading. |
| `04-ssm-hybrid.yml` | State-space, linear-attention, RNN-style and hybrid models. |
| `05-looped-recursive.yml` | Looped and recursive transformers, recurrent depth, adaptive computation, latent reasoning, parameter sharing across depth. |
| `06-small-models.yml` | Small-model reports, distillation, scaling laws, data quality, test-time compute. |
| `07-long-context.yml` | Position encodings, context extension, long-context benchmarks. |
| `08-serving-systems.yml` | Serving systems, scheduling, batching, disaggregation, offloading, prefix caching. |
| `09-attention-kv-cache.yml` | Attention kernels, KV-cache compression and eviction, sparse attention. |
| `10-speculative-decoding.yml` | Speculative, parallel and multi-token decoding. |
| `11-quantization.yml` | Weight, activation and KV quantization, low-bit formats, ternary and binary models. |
| `12-pruning-sparsity.yml` | Pruning, activation sparsity, layer dropping, early exit. |
| `13-efficient-fine-tuning.yml` | PEFT methods, preference optimization, RL post-training. |
| `14-benchmarks-evaluation.yml` | Quality benchmarks and evaluation methodology. |
| `15-inference-benchmarking.yml` | Performance measurement: MLPerf, roofline analyses, serving simulators, energy. |

A paper goes in exactly one file: the one about its main contribution. A KV-cache quantization
paper goes in 11 if it is mainly a quantization method, in 09 if the quantization serves a cache
design.

## Learning (`data/learning/` → `papers/learning.md`)

Books, courses, lectures, handbooks, blog posts and from-scratch code meant for learning. Each file
is one section; `kind` says what form it takes.
