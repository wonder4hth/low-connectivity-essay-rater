# essay-feedback

Offline, structured writing feedback for language learners. A 3-tier pipeline:
deterministic metrics (word/sentence counts, readability, CEFR vocabulary
distribution) computed locally with no model involved, plus a local LLM for the
genuinely qualitative judgments (grammar, argument quality, coherence). See
`spec.md` for the full spec.

## Prerequisites

- Python 3.10+
- [Ollama](https://ollama.com) installed and running locally
- The model pulled once (requires network the first time only):

  ```
  ollama pull llama3.2:3b
  ```

## Install

```
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Usage

```
essay-feedback path/to/essay.txt
# writes path/to/essay-feedback.md, prints the report to stdout

cat path/to/essay.txt | essay-feedback
# writes ./feedback.md

essay-feedback path/to/essay.txt -o custom-name.md

essay-feedback path/to/essay.txt --json
# writes path/to/essay-feedback.json, validated against schemas/feedback_schema.json

essay-feedback path/to/essay.txt --lang zh
# writes path/to/essay-feedback.zh.md, with labels and explanations in
# Simplified Chinese (essay-quoted English phrases stay in English)
```

### Web UI

```
essay-feedback-web
# then open http://127.0.0.1:5000 -- paste or upload an essay, pick a
# language, download the result as Markdown or JSON. Binds to 127.0.0.1 only,
# so this stays offline exactly like the CLI.
```

## Layout

- `essay_feedback/text_metrics.py` — deterministic word/sentence counts and
  readability indices (Flesch-Kincaid, Coleman-Liau), via `textstat`
- `essay_feedback/cefr_lexicon.py` — deterministic CEFR vocabulary-level
  distribution, built from the bundled wordlists in `essay_feedback/data/`
- `essay_feedback/prompt.py` / `model.py` — the local LLM call (`llama3.2:3b`,
  JSON mode, seed offset per retry attempt), scoped to only the qualitative
  fields tier 1 can't compute (grammar, argument quality, coherence
  commentary, vocabulary upgrade suggestions)
- `essay_feedback/feedback.py` — merges tier 1 + tier 2, validates against
  `schemas/feedback_schema.json` plus a language-contract check, retries on
  failure, renders Markdown, JSON, or HTML
- `essay_feedback/cli.py` — CLI entrypoint
- `essay_feedback/web.py`, `essay_feedback/templates/` — local Flask web UI
- `essay_feedback/data/` — bundled CEFR-J / Octanove vocabulary CSVs (see
  `ATTRIBUTION.md` for license/citation)
- `schemas/feedback_schema.json` — the report's JSON Schema
- `examples/essay-feedback-template.md` — worked example / target output shape
