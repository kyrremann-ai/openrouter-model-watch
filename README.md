# openrouter-model-watch

Track the OpenRouter model catalogue between runs. Each run saves a snapshot, compares it with the previous one and writes a Markdown report with new and removed models, price changes, context-length changes and, if you give it a workload, the monthly cost impact.

Python 3.10+, standard library only.

## Usage

```bash
python model_watch.py                      # first run saves a snapshot
python model_watch.py                      # later runs diff against the last snapshot

# include monthly cost impact for a workload (tokens per month)
python model_watch.py --in-tokens 50000000 --out-tokens 10000000

# list specific models in the report
python model_watch.py --watch anthropic/claude-sonnet-4 openai/gpt-4o

# run from a saved API response instead of calling the API
python model_watch.py --input models.json
```

Snapshots go to `snapshots/`, reports to `reports/`. Run it weekly with cron or a scheduled GitHub Action.

## Example report (illustrative numbers)

```markdown
# Model watch 2026-12-17

412 models now, 410 in previous snapshot: 3 added, 1 removed, 2 price changes.

## Price changes (USD per 1M tokens)

| Model | Input | Output | Monthly cost delta |
|---|---|---|---|
| `a/two` | $3 → $2 | $15 → $10 | -20.00 USD |
```

## Tests

```bash
pip install pytest
pytest
```

## License

MIT, see [LICENSE](LICENSE).
