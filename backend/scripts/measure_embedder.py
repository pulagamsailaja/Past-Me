"""Measure the embedder inside the container: load time, speed, peak memory.

    docker run --rm --memory=512m past-me-backend:local python scripts/measure_embedder.py

Measures this process only (Python + ONNX Runtime + the model), the same
pieces the API process loads. Linux only (reads ru_maxrss in KB).
"""

import resource
import sys
import time
from pathlib import Path

# Run as "python scripts/measure_embedder.py": make the app package importable.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

def peak_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def main() -> None:
    print(f"python baseline        {peak_mb():7.1f} MB peak")

    start = time.perf_counter()
    from app.embeddings import get_model

    model = get_model()
    print(f"model load             {time.perf_counter() - start:7.2f} s     {peak_mb():7.1f} MB peak")

    start = time.perf_counter()
    model.embed_batch(["I woke up, had my coffee and worked on Past Me."])
    print(f"first embedding        {time.perf_counter() - start:7.3f} s     {peak_mb():7.1f} MB peak")

    journal = "These days are hard for me, but I keep writing. " * 30  # ~300 words: truncated at 256 tokens
    start = time.perf_counter()
    model.embed_batch([journal] * 16)
    elapsed = time.perf_counter() - start
    print(f"16 long journals       {elapsed:7.2f} s     {peak_mb():7.1f} MB peak  ({elapsed / 16 * 1000:.0f} ms each)")


if __name__ == "__main__":
    main()
