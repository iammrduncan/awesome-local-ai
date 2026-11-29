# Discovery searches

Run the searches for the categories in scope. Each `find` hides entries already listed and entries
in `data/rejected.yml`. `--created-after` set to the date of the last sweep (see the last
"sweep" commit, or `data/stats.json` `updated`) narrows a sweep to newcomers; leave it off to look
for established projects the list is missing.

## GitHub, by category

| Category file | Searches |
| --- | --- |
| `02-inference-engines` | `--topic llm-inference --topic inference-engine --topic llm-serving --topic llama-cpp --topic gguf --topic vllm --topic mlx --topic cuda-kernels` and `--query "inference engine llm"` |
| `03-runners` | `--topic local-llm --topic ollama --topic local-ai --topic llm-runner --topic self-hosted-ai` |
| `04-chat-uis` | `--topic chatgpt-ui --topic llm-ui --topic ollama-gui --topic chat-ui --topic webui --min-stars 1000` |
| `05-agent-harnesses` | `--topic coding-agent --topic ai-coding --topic coding-assistant --topic swe-agent --topic computer-use --topic cli-agent` |
| `06-eval-harnesses` | `--topic llm-evaluation --topic llm-eval --topic benchmark --query "llm benchmark inference throughput"` |
| `07-agent-frameworks` | `--topic ai-agents --topic agent-framework --topic structured-output --topic constrained-decoding --topic mcp-server --min-stars 2000` |
| `08-quantization` | `--topic quantization --topic llm-quantization --topic gptq --topic awq --topic gguf` |
| `09-fine-tuning` | `--topic fine-tuning --topic lora --topic qlora --topic rlhf --topic grpo --topic llm-training` |
| `10-rag` | `--topic rag --topic retrieval-augmented-generation --topic vector-database --topic embeddings --topic document-parsing --topic pdf-to-markdown --min-stars 1000` |
| `11-speech` | `--topic text-to-speech --topic tts --topic speech-recognition --topic asr --topic whisper --topic voice-assistant` |
| `12-image-video` | `--topic stable-diffusion --topic comfyui --topic diffusion-models --topic text-to-video --topic image-generation --min-stars 1000` |
| `13-multimodal` | `--topic vlm --topic vision-language-model --topic multimodal-llm --topic ocr` |
| `14-gateways` | `--topic llm-gateway --topic llm-proxy --topic openai-compatible --topic model-management` |
| `15-distributed` | `--topic distributed-inference --topic llm-d --query "distributed llm inference home cluster"` |
| `16-mobile-edge` | `--topic on-device-ai --topic edge-ai --topic mobile-llm --topic webgpu --topic tinyml --topic npu` |
| `17-hardware` | `--topic gpu-monitoring --topic nvidia-gpu --topic rocm --query "vram calculator llm"` |
| `18-models` | `--topic large-language-model --topic open-weights --topic llm --min-stars 5000` (then check each family's official org) |
| `21-related-lists` | `--query "awesome local llm" --query "awesome llm inference" --topic awesome-list --min-stars 500` |

Example:

```bash
python3 scripts/awesome.py find github --topic llm-inference --topic inference-engine \
  --created-after 2026-06-01 --min-stars 200
```

GitHub topics are applied by authors and are incomplete. A strong project with no topics only
shows up in a `--query` search or on the web, so do both.

## Papers

```bash
python3 scripts/awesome.py find hf-papers --days 30 --min-upvotes 15
python3 scripts/awesome.py find arxiv --since 2026-06-01 \
  --query "looped transformer" --query "recurrent depth" --query "recursive reasoning" \
  --query "latent reasoning" --query "mixture of recursions"
```

Useful arXiv phrases by section:

| Paper file | Phrases |
| --- | --- |
| `02-architectures` | "grouped query attention", "multi-head latent attention", "gated attention", "technical report" (filter hard) |
| `03-moe` | "mixture of experts", "expert offloading", "expert parallelism" |
| `04-ssm-hybrid` | "state space model", "linear attention", "hybrid architecture", "delta rule" |
| `05-looped-recursive` | "looped transformer", "recurrent depth", "recursive reasoning", "latent reasoning", "adaptive computation", "parameter sharing layers", "universal transformer" |
| `06-small-models` | "small language model", "knowledge distillation language model", "test-time compute", "scaling law" |
| `07-long-context` | "context extension", "position interpolation", "rotary position embedding", "long context" |
| `08-serving-systems` | "LLM serving", "disaggregated inference", "prefill decode", "continuous batching", "offloading inference" |
| `09-attention-kv-cache` | "KV cache compression", "KV cache eviction", "sparse attention", "attention kernel" |
| `10-speculative-decoding` | "speculative decoding", "draft model", "multi-token prediction", "parallel decoding" |
| `11-quantization` | "post-training quantization LLM", "low-bit", "FP4", "quantization-aware training LLM", "1-bit" |
| `12-pruning-sparsity` | "LLM pruning", "activation sparsity", "layer pruning", "early exit" |
| `13-efficient-fine-tuning` | "parameter-efficient fine-tuning", "low-rank adaptation", "preference optimization", "GRPO" |
| `14-benchmarks-evaluation` | "benchmark language models", "LLM evaluation", "contamination" |
| `15-inference-benchmarking` | "LLM inference benchmark", "roofline", "energy consumption inference", "serving simulator" |

For each paper candidate, `lookup` the id, read the abstract, and check whether it has code
(Hugging Face papers pages and the abstract usually link it). A paper with a public implementation
and real numbers beats a position paper on the same topic.

## Web

`find` cannot see launches announced only on blogs, model cards, release notes or social media.
Search the web for the period since the last sweep, for example: "new open-weight model release",
"llama.cpp new feature", "vLLM release notes", "local LLM inference engine new", "r/LocalLLaMA
best new tools". Verify everything you find with `lookup` before adding it.
