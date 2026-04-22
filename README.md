# Danish Machine Translation Datasets

Pipeline for building Danish–X parallel corpora from [OPUS](https://opus.nlpl.eu), with quality filtering and upload to HuggingFace Hub. All datasets use Danish as the source language.

## Published datasets

| Language pair | Dataset | Pairs |
|---------------|---------|-------|
| Danish → Ukrainian | [oliverkinch/machine-translation-da-uk](https://huggingface.co/datasets/oliverkinch/machine-translation-da-uk) | ~1.7M |
| Danish → Arabic | [oliverkinch/machine-translation-da-ar](https://huggingface.co/datasets/oliverkinch/machine-translation-da-ar) | ~2.5M |

Each dataset has columns `danish`, `<target_language>`, and `source` (OPUS corpus name), matching the format of [oliverkinch/machine-translation-da-en](https://huggingface.co/datasets/oliverkinch/machine-translation-da-en).

## Filtering

All pairs are filtered by:

| Rule | Criterion |
|------|-----------|
| Min words (Danish) | ≥ 4 |
| Min words (target) | ≥ 3 |
| Max words (either side) | ≤ 150 |
| Word-count length ratio | 0.4 – 2.5 |
| URLs | Rejected |
| Danish script | ≥ 70% Latin characters |
| Target script | ≥ 50% expected script (Cyrillic, Arabic, etc.) |
| Deduplication | Exact match on Danish side |

## Usage

### Setup

```bash
cp .env.example .env
# Add your HuggingFace token to .env: HF_TOKEN=hf_...
uv sync
```

### Build a dataset

```bash
# Dry run — print per-corpus stats without writing output
uv run python build.py --config configs/da-uk.yaml --dry-run

# Build locally
uv run python build.py --config configs/da-uk.yaml --output data/da-uk.parquet

# Build and push to HuggingFace Hub
uv run python build.py --config configs/da-uk.yaml \
    --output data/da-uk.parquet \
    --push-to-hub oliverkinch/machine-translation-da-uk
```

### Push a dataset card

```bash
uv run python push_card.py cards/da-uk.md oliverkinch/machine-translation-da-uk
```

## Adding a new language pair

1. Check what OPUS corpora are available for the language pair:
   ```
   https://opus.nlpl.eu/opusapi/?source=da&target=<lang>&preprocessing=moses&version=latest
   ```

2. Create a config in `configs/da-<lang>.yaml` following the existing examples. Key fields:
   - `lang.pair` — e.g. `da-zh`
   - `lang.target_field` — column name in output, e.g. `chinese`
   - `lang.target_ext` — file extension inside OPUS zip, e.g. `.zh`
   - `lang.target_script_range` — Unicode range for script detection, e.g. `\u4E00-\u9FFF`
   - `lang.source_ext` / `lang.target_ext` — note OPUS uses alphabetical ordering for the pair in the URL (e.g. `ar-da`, not `da-ar`)

3. Create a dataset card in `cards/da-<lang>.md`.

4. Run and push:
   ```bash
   uv run python build.py --config configs/da-<lang>.yaml \
       --output data/da-<lang>.parquet \
       --push-to-hub oliverkinch/machine-translation-da-<lang>
   uv run python push_card.py cards/da-<lang>.md oliverkinch/machine-translation-da-<lang>
   ```

## Repo structure

```
├── build.py              # Build script: download → filter → dedup → push
├── push_card.py          # Upload a dataset card to HuggingFace Hub
├── pyproject.toml
├── uv.lock
├── .env.example
├── configs/
│   ├── da-uk.yaml        # Danish–Ukrainian corpus config
│   └── da-ar.yaml        # Danish–Arabic corpus config
└── cards/
    ├── da-uk.md          # HuggingFace dataset card for da-uk
    └── da-ar.md          # HuggingFace dataset card for da-ar
```
