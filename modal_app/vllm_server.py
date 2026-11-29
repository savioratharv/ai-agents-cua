"""vLLM on one Modal H100, serving one 9B model behind an API key (Modal secret `vllm-api-key`).

    CUA_MODEL=holo   modal deploy modal_app/vllm_server.py      # -> app cua-vllm-holo
    CUA_MODEL=uimate modal deploy modal_app/vllm_server.py      # -> app cua-vllm-uimate
    modal app stop cua-vllm-holo                                # GPU off

Same output limits for both models: thinking on, the reasoning parser splits it out, and requests set
thinking_token_budget=1024 and max_tokens=1536 (harness/llm.py). vLLM forces </think> when the budget runs out.

One container by default; CUA_REPLICAS=2 pins two identical replicas for a guarded
parallel run. Two-replica deployments require the controller shutdown watchdog.
Weights and vLLM's compile cache live on Modal Volumes, so restarts skip both.
"""

import json
import os
import subprocess

import modal

MODEL = os.environ.get("CUA_MODEL", "holo")
MODELS = {
    "holo": {
        "repo": "Hcompany/Holo-3.1-9B", "revision": "bcd6a36af9f100f57cba28e2bf6481ac3feedf33",
        "served_name": "holo", "images": 6,  # same window as UI-Mate
        # H Company's recommended function-calling setup for Holo3.1 (hub.hcompany.ai, local inference).
        "extra": ["--enable-auto-tool-choice", "--tool-call-parser", "qwen3_coder",
                  "--chat-template-content-format", "openai"],
    },
    "uimate": {
        "repo": "tencent/UI-Mate-9B", "revision": "05dd5f2975195a5bb03d4363e8767f12158c8421",
        "served_name": "UI_Mate", "images": 6,  # images_to_keep=5 plus the kept step-0 screenshot
        "extra": [],  # UI-Mate's agent parses its own XML tool calls from the text
    },
}
CFG = MODELS[MODEL]
VLLM_VERSION = "0.33.0"
PORT = 8000
REPLICAS = int(os.environ.get("CUA_REPLICAS", "1"))
if REPLICAS not in (1, 2):
    raise ValueError("CUA_REPLICAS must be 1 or 2")

# vLLM's official image: it includes the CUDA toolkit (nvcc), which vLLM needs to JIT-compile kernels at startup.
image = (
    modal.Image.from_registry(f"vllm/vllm-openai:v{VLLM_VERSION}", add_python="3.12")
    .entrypoint([])
    .env({"CUA_MAX_SEQS": os.environ.get("CUA_MAX_SEQS", "128"), "CUA_MODEL": MODEL, "HF_XET_HIGH_PERFORMANCE": "1", "VLLM_USAGE_STATS": "0"})
)
hf_cache = modal.Volume.from_name("cua-hf-cache", create_if_missing=True)
vllm_cache = modal.Volume.from_name("cua-vllm-cache", create_if_missing=True)
app = modal.App(f"cua-vllm-{MODEL}")


@app.function(
    image=image,
    gpu=os.environ.get("CUA_GPU", "H100"),
    secrets=[modal.Secret.from_name("vllm-api-key")],
    volumes={"/root/.cache/huggingface": hf_cache, "/root/.cache/vllm": vllm_cache},
    min_containers=2 if REPLICAS == 2 else 0,
    max_containers=REPLICAS,
    scaledown_window=5 * 60,
    timeout=24 * 60 * 60,
)
@modal.concurrent(max_inputs=8 if REPLICAS == 2 else 256)
@modal.web_server(port=PORT, startup_timeout=30 * 60)
def serve():
    cmd = [
        "vllm", "serve", CFG["repo"], "--revision", CFG["revision"],
        "--served-model-name", CFG["served_name"],
        "--host", "0.0.0.0", "--port", str(PORT),
        "--api-key", os.environ["VLLM_API_KEY"],
        "--dtype", "bfloat16",
        "--max-model-len", "65536",
        "--limit-mm-per-prompt", json.dumps({"image": CFG["images"], "video": 0}),
        "--max-num-seqs", os.environ.get("CUA_MAX_SEQS", "128"),
        "--max-num-batched-tokens", "16384",
        "--gpu-memory-utilization", "0.92",
        "--enable-prefix-caching",
        "--reasoning-parser", "qwen3",
        "--reasoning-config", json.dumps({"reasoning_start_str": "<think>", "reasoning_end_str": "</think>"}),
        "--uvicorn-log-level", "warning",
        *CFG["extra"],
    ]
    print("starting:", " ".join(c if "VLLM_API_KEY" not in c else "<key>" for c in cmd).replace(os.environ["VLLM_API_KEY"], "<key>"))
    subprocess.Popen(cmd)
