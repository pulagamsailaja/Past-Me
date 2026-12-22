"""Download the ONNX export of all-MiniLM-L6-v2 and its tokenizer.

Used by the Dockerfile (at build time) and by CI. Locally:

    python scripts/fetch_model.py --dest models/all-MiniLM-L6-v2
"""

import argparse
from pathlib import Path

from huggingface_hub import hf_hub_download

REPO = "sentence-transformers/all-MiniLM-L6-v2"
FILES = [
    "tokenizer.json",
    "onnx/model.onnx",              # fp32, about 90 MB
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dest", default="/opt/models/all-MiniLM-L6-v2")
    parser.add_argument("--revision", default="main", help="Hugging Face branch, tag or commit")
    args = parser.parse_args()

    dest = Path(args.dest)
    for name in FILES:
        path = hf_hub_download(REPO, name, revision=args.revision, local_dir=dest)
        print(f"{name}: {Path(path).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
