#!/usr/bin/env python3
"""
Generic OPUS parallel corpus builder for Danish + target language.

Config (yaml) drives everything — language codes, field names, script filters,
and the corpus list. See configs/da-uk.yaml and configs/da-ar.yaml for examples.

Usage:
  # Dry run — print per-corpus stats, no output written
  python build.py --config configs/da-ar.yaml --dry-run

  # Build locally
  python build.py --config configs/da-ar.yaml --output data/da-ar.parquet

  # Build and push to HuggingFace Hub
  python build.py --config configs/da-ar.yaml --output data/da-ar.parquet \\
      --push-to-hub oliverkinch/machine-translation-da-ar
"""

import argparse
import io
import os
import re
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd
import requests
import yaml
try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(**_): pass  # type: ignore[misc]
from tqdm import tqdm

load_dotenv()

LATIN_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
URL_RE = re.compile(r"(https?://|www\.)\S+")

# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def download_zip(url: str, corpus: str, cache_dir: Path) -> bytes:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{corpus}.zip"
    if cache_path.exists():
        print(f"  [cache] {corpus}")
        return cache_path.read_bytes()

    print(f"  [download] {corpus} from {url}")
    response = requests.get(url, stream=True, timeout=300)
    response.raise_for_status()
    total = int(response.headers.get("content-length", 0))
    chunks = []
    with tqdm(total=total, unit="B", unit_scale=True, desc=corpus, leave=False) as bar:
        for chunk in response.iter_content(chunk_size=1 << 16):
            chunks.append(chunk)
            bar.update(len(chunk))
    data = b"".join(chunks)
    cache_path.write_bytes(data)
    return data


def extract_pairs(data: bytes, corpus: str, src_ext: str, tgt_ext: str) -> list[tuple[str, str]]:
    """Extract (source, target) sentence pairs from a Moses zip archive."""
    pairs = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = zf.namelist()
        src_file = next((n for n in names if n.endswith(src_ext)), None)
        tgt_file = next((n for n in names if n.endswith(tgt_ext)), None)
        if src_file is None or tgt_file is None:
            print(f"  [warn] {corpus}: could not find {src_ext}/{tgt_ext} files in zip (found: {names})")
            return pairs
        src_lines = zf.read(src_file).decode("utf-8").splitlines()
        tgt_lines = zf.read(tgt_file).decode("utf-8").splitlines()
        if len(src_lines) != len(tgt_lines):
            print(f"  [warn] {corpus}: line count mismatch ({len(src_lines)} src vs {len(tgt_lines)} tgt)")
        pairs = list(zip(src_lines, tgt_lines))
    return pairs


# ---------------------------------------------------------------------------
# Quality filters
# ---------------------------------------------------------------------------

def _script_ratio(text: str, pattern: re.Pattern) -> float:
    letters = [c for c in text if unicodedata.category(c).startswith("L")]
    if not letters:
        return 0.0
    return sum(1 for c in letters if pattern.match(c)) / len(letters)


def make_filter(target_script_range: str):
    """Return a filter function for the given Unicode script range (e.g. '\\u0400-\\u04FF')."""
    target_re = re.compile(f"[{target_script_range}]")

    def passes_filters(da: str, tgt: str) -> bool:
        da = da.strip()
        tgt = tgt.strip()
        if not da or not tgt:
            return False

        da_words = da.split()
        tgt_words = tgt.split()
        n_da = len(da_words)
        n_tgt = len(tgt_words)

        if n_da < 4 or n_tgt < 3:
            return False
        if n_da > 150 or n_tgt > 150:
            return False

        ratio = n_da / n_tgt
        if ratio < 0.4 or ratio > 2.5:
            return False

        if URL_RE.search(da) or URL_RE.search(tgt):
            return False

        # Danish must be predominantly Latin script
        if _script_ratio(da, LATIN_RE) < 0.70:
            return False

        # Target must be predominantly in its expected script
        if _script_ratio(tgt, target_re) < 0.50:
            return False

        return True

    return passes_filters


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def build(config_path: str, output: str | None, push_to_hub: str | None, dry_run: bool) -> None:
    with open(config_path) as f:
        config = yaml.safe_load(f)

    lang = config["lang"]
    source_field: str = lang["source_field"]   # e.g. "danish"
    target_field: str = lang["target_field"]   # e.g. "arabic"
    src_ext: str = lang["source_ext"]          # e.g. ".da"
    tgt_ext: str = lang["target_ext"]          # e.g. ".ar"
    pair_name: str = lang["pair"]              # e.g. "da-ar"
    cache_dir = Path.home() / ".cache" / "opus" / pair_name

    passes_filters = make_filter(lang["target_script_range"])

    seen_source: set[str] = set()
    all_records: list[dict] = []

    for corpus_cfg in config["corpora"]:
        corpus = corpus_cfg["name"]
        url = corpus_cfg["url"]
        print(f"\n=== {corpus} ===")

        raw_data = download_zip(url, corpus, cache_dir)
        pairs = extract_pairs(raw_data, corpus, src_ext, tgt_ext)
        print(f"  raw pairs: {len(pairs):,}")

        kept = 0
        dupes = 0
        filtered = 0
        records = []

        for da, tgt in pairs:
            if not passes_filters(da, tgt):
                filtered += 1
                continue
            key = da.strip().lower()
            if key in seen_source:
                dupes += 1
                continue
            seen_source.add(key)
            records.append({source_field: da.strip(), target_field: tgt.strip(), "source": corpus})
            kept += 1

        print(f"  kept: {kept:,}  |  filtered: {filtered:,}  |  dupes: {dupes:,}")
        all_records.extend(records)

    print(f"\nTotal pairs kept: {len(all_records):,}")

    if dry_run:
        print("\n[dry-run] No output written.")
        return

    if output is None and push_to_hub is None:
        print("\n[warn] No --output or --push-to-hub specified; nothing written.")
        return

    df = pd.DataFrame(all_records, columns=[source_field, target_field, "source"])

    if output:
        out_path = Path(output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out_path, index=False)
        print(f"\nSaved {len(df):,} pairs to {out_path}")

    if push_to_hub:
        from datasets import Dataset

        hf_token = os.environ.get("HF_TOKEN")
        if not hf_token:
            raise RuntimeError("HF_TOKEN environment variable not set (see .env.example)")

        dataset = Dataset.from_pandas(df, preserve_index=False)
        dataset.push_to_hub(
            push_to_hub,
            token=hf_token,
            commit_message=f"Add {len(df):,} {pair_name} pairs from OPUS",
        )
        print(f"\nPushed to https://huggingface.co/datasets/{push_to_hub}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Build Danish+X parallel MT dataset from OPUS")
    parser.add_argument(
        "--config",
        required=True,
        help="Path to language-pair yaml config, e.g. datasets_ar.yaml",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Path to output Parquet file, e.g. data/da-ar.parquet",
    )
    parser.add_argument(
        "--push-to-hub",
        default=None,
        metavar="REPO_ID",
        help="HuggingFace Hub repo ID, e.g. oliverkinch/machine-translation-da-ar",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Download and filter but do not write output or push to hub",
    )
    args = parser.parse_args()
    build(args.config, args.output, args.push_to_hub, args.dry_run)


if __name__ == "__main__":
    main()
