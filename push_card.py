#!/usr/bin/env python3
"""Upload a dataset card (README.md) to a HuggingFace Hub dataset repo.

Usage:
  uv run python push_card.py cards/da-uk.md oliverkinch/machine-translation-da-uk
"""
import os
import sys

try:
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=".env")
except ImportError:
    pass

from huggingface_hub import HfApi


def main() -> None:
    if len(sys.argv) != 3:
        print("Usage: push_card.py <card_path> <repo_id>")
        sys.exit(1)

    card_path, repo_id = sys.argv[1], sys.argv[2]
    token = os.environ.get("HF_TOKEN")
    if not token:
        print("Error: HF_TOKEN not set (see .env.example)")
        sys.exit(1)

    api = HfApi(token=token)
    api.create_repo(repo_id, repo_type="dataset", exist_ok=True)
    api.upload_file(
        path_or_fileobj=card_path,
        path_in_repo="README.md",
        repo_id=repo_id,
        repo_type="dataset",
        commit_message=f"Update dataset card",
    )
    print(f"Pushed {card_path} to https://huggingface.co/datasets/{repo_id}")


if __name__ == "__main__":
    main()
