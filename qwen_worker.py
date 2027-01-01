"""Single offline request, run with the dedicated MLX interpreter only."""

import base64
import contextlib
import io
import json
import resource
import sys
import time
from pathlib import Path


def respond(question, batch):
    started = time.perf_counter()
    import mlx.core as mx
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template
    from PIL import Image

    folder = (
        Path(sys.argv[2])
        if len(sys.argv) == 3
        else Path.home() / ".local/share/cinegabai-mlx/model"
    )
    config = json.loads((folder / "config.json").read_text())
    model, processor = load(str(folder), trust_remote_code=False)
    prompt = apply_chat_template(processor, config, question, num_images=1)
    ready = time.perf_counter()
    texts = []
    inputs = outputs = 0
    for encoded in json.loads(batch):
        image = Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGB")
        answer = generate(
            model,
            processor,
            prompt,
            image=[image],
            temperature=0.0,
            max_tokens=40,
            verbose=False,
        )
        texts.append(answer.text.strip())
        inputs += answer.prompt_tokens
        outputs += answer.generation_tokens
    mx.synchronize()
    stats = {
        "load_s": round(ready - started, 3),
        "inference_s": round(time.perf_counter() - ready, 3),
        "prompt_tokens": inputs,
        "output_tokens": outputs,
        "mlx_peak_bytes": mx.get_peak_memory(),
        "rss_peak_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    return {"texts": texts, "stats": stats}


if __name__ == "__main__":
    with contextlib.redirect_stdout(sys.stderr):
        reply = respond(sys.argv[1], sys.stdin.buffer.read())
    print(json.dumps(reply))
