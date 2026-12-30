"""Single offline request, run with the dedicated MLX interpreter only."""

import contextlib
import io
import json
import resource
import sys
import time
from pathlib import Path


def respond(question, png):
    started = time.perf_counter()
    import mlx.core as mx
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template
    from PIL import Image

    folder = Path.home() / ".local/share/cinegabai-mlx/model"
    config = json.loads((folder / "config.json").read_text())
    model, processor = load(str(folder), trust_remote_code=False)
    prompt = apply_chat_template(processor, config, question, num_images=1)
    image = Image.open(io.BytesIO(png)).convert("RGB")
    ready = time.perf_counter()
    answer = generate(
        model,
        processor,
        prompt,
        image=[image],
        temperature=0.0,
        max_tokens=80,
        verbose=False,
    )
    mx.synchronize()
    stats = {
        "load_s": round(ready - started, 3),
        "inference_s": round(time.perf_counter() - ready, 3),
        "prompt_tokens": answer.prompt_tokens,
        "output_tokens": answer.generation_tokens,
        "decode_tps": round(answer.generation_tps, 2),
        "mlx_peak_bytes": mx.get_peak_memory(),
        "rss_peak_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    return {"text": answer.text.strip(), "stats": stats}


if __name__ == "__main__":
    with contextlib.redirect_stdout(sys.stderr):
        reply = respond(sys.argv[1], sys.stdin.buffer.read())
    print(json.dumps(reply))
