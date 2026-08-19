import html
import json
import re
import sys
from pathlib import Path

import jsonschema

from .cefr_lexicon import cefr_distribution
from .model import call_model
from .prompt import SYSTEM_PROMPTS, build_context
from .text_metrics import MAX_WORDS, MIN_WORDS, length_metrics, readability_metrics

_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "feedback_schema.json"

_CJK_RE = re.compile(r"[一-鿿]")


class EssayTooShortError(ValueError):
    pass


class FeedbackGenerationError(RuntimeError):
    pass


class _BadGeneration(Exception):
    """Internal: output failed schema or language-contract validation. Caught
    inside the retry loop, never raised to callers."""


_MAX_ATTEMPTS = 3  # small local models occasionally emit malformed/incomplete
# JSON (missing a key, an empty string where content was required, an invalid
# CEFR code) or violate the English/Chinese language contract (translating an
# essay phrase into Chinese instead of upgrading it in English); a couple of
# retries clears most of these without surfacing a raw error to the user.


def _load_schema() -> dict:
    return json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))


def _assert_stays_english(label: str, text: str) -> None:
    # "original"/"upgraded"/"revised" fields must be the literal English essay
    # phrases (the point is to teach English, not translate it away). A small
    # local model asked to "respond in Chinese" will sometimes translate these
    # too, despite instructions -- catch that here rather than shipping it.
    cjk_chars = len(_CJK_RE.findall(text))
    if text and cjk_chars / len(text) > 0.2:
        raise _BadGeneration(f"{label} should stay in English but looks translated: {text!r}")


def _check_language_contract(data: dict) -> None:
    for s in data["vocabulary"]["upgrade_suggestions"]:
        _assert_stays_english("upgrade_suggestions.original", s["original"])
        _assert_stays_english("upgrade_suggestions.upgraded", s["upgraded"])
    for c in data["grammar"]["corrections"]:
        _assert_stays_english("corrections.original", c["original"])
        _assert_stays_english("corrections.revised", c["revised"])


def _assemble(llm_output: dict, length: dict, vocab_metrics: dict, readability: dict) -> dict:
    return {
        "length": length,
        "vocabulary": {
            "overall_cefr": vocab_metrics["overall_cefr"],
            "distribution": vocab_metrics["distribution"],
            "good_usage": vocab_metrics["good_usage"],
            "upgrade_suggestions": llm_output["vocabulary"]["upgrade_suggestions"],
        },
        "grammar": llm_output["grammar"],
        "informative_persuasive": llm_output["informative_persuasive"],
        "coherence": {
            **llm_output["coherence"],
            "flesch_kincaid_grade": readability["flesch_kincaid_grade"],
            "coleman_liau_index": readability["coleman_liau_index"],
        },
    }


def collect_feedback_data(essay_text: str, lang: str = "en") -> dict:
    """Runs the deterministic feature-extraction tier, then the local-LLM tier
    for the genuinely qualitative sections, and returns one dict matching
    schemas/feedback_schema.json. `lang` ("en" or "zh") controls the language of
    explanatory/prose text; essay-quoted English phrases are never translated."""
    if lang not in SYSTEM_PROMPTS:
        raise ValueError(f"Unsupported lang {lang!r}; choose one of {sorted(SYSTEM_PROMPTS)}")

    length = length_metrics(essay_text, lang=lang)
    word_count = length["word_count"]
    if word_count < MIN_WORDS:
        raise EssayTooShortError(
            f"Input essay too short for meaningful analysis "
            f"(minimum {MIN_WORDS} words required, got {word_count})."
        )
    if word_count > MAX_WORDS:
        print(
            f"Warning: essay is {word_count} words, above the {MAX_WORDS}-word "
            "soft limit this tool is tuned for. Proceeding, but results may be "
            "less reliable.",
            file=sys.stderr,
        )

    readability = readability_metrics(essay_text)
    vocab_metrics = cefr_distribution(essay_text)

    llm_context = build_context(essay_text, vocab_metrics["overall_cefr"], readability)
    schema = _load_schema()

    last_error: Exception | None = None
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        llm_output = call_model(SYSTEM_PROMPTS[lang], llm_context, seed_offset=attempt - 1)
        try:
            data = _assemble(llm_output, length, vocab_metrics, readability)
            jsonschema.validate(data, schema)
            if lang == "zh":
                _check_language_contract(data)
        except (jsonschema.ValidationError, KeyError, TypeError, _BadGeneration) as e:
            last_error = e
            print(
                f"Warning: model output failed validation on attempt {attempt} "
                f"({e}); {'retrying' if attempt < _MAX_ATTEMPTS else 'giving up'}.",
                file=sys.stderr,
            )
            continue
        return data

    raise FeedbackGenerationError(
        f"The local model produced malformed output {_MAX_ATTEMPTS} times in a "
        f"row and could not be validated against the expected schema "
        f"(last error: {last_error}). Try again, or try a different model."
    )


_LABELS = {
    "en": {
        "length_header": "### Length",
        "word_count": "Word Count: {n} words.",
        "sentence_count": "Sentence Count: {n} (avg {avg} words/sentence).",
        "assessment": "Assessment: {text}",
        "vocab_header": "### Vocabulary (CEFR level)",
        "overall_level": "Overall Level: {level}",
        "distribution": "CEFR Distribution: {text}",
        "good_usage": "Good Usage:",
        "none_found": "- (none found)",
        "upgrade_suggestions": "Upgrade Suggestions:",
        "grammar_header": "### Grammar",
        "accuracy": "Accuracy: {text}",
        "sentence_variety": "Sentence Variety: {text}",
        "corrections": "Correction/Refinement:",
        "persuasive_header": "### Informative/Persuasive Elements",
        "clarity": "Clarity of Stance: {text}",
        "depth": "Argumentation Depth: {text}",
        "coherence_header": "### Coherence",
        "transitions": "Transitions: {text}",
        "paragraph_structure": "Paragraph Structure: {text}",
        "readability": "Readability: Flesch-Kincaid Grade {fk}, Coleman-Liau Index {cl}",
    },
    "zh": {
        "length_header": "### 篇幅",
        "word_count": "字数:{n} 词。",
        "sentence_count": "句子数:{n}(平均每句 {avg} 词)。",
        "assessment": "评估:{text}",
        "vocab_header": "### 词汇水平(CEFR 等级)",
        "overall_level": "总体水平:{level}",
        "distribution": "CEFR 等级分布:{text}",
        "good_usage": "用得好的词汇:",
        "none_found": "- (未发现)",
        "upgrade_suggestions": "升级建议:",
        "grammar_header": "### 语法",
        "accuracy": "准确性:{text}",
        "sentence_variety": "句式多样性:{text}",
        "corrections": "修改建议:",
        "persuasive_header": "### 论述与说服力",
        "clarity": "立场清晰度:{text}",
        "depth": "论证深度:{text}",
        "coherence_header": "### 连贯性",
        "transitions": "过渡衔接:{text}",
        "paragraph_structure": "段落结构:{text}",
        "readability": "可读性:Flesch-Kincaid 年级难度 {fk},Coleman-Liau 指数 {cl}",
    },
}


_UNLISTED_LABEL = {"en": "unlisted", "zh": "未收录"}


def _level_label(level: str, lang: str) -> str:
    # CEFR codes (A1-C2) are language-neutral and stay as-is; only the
    # "unlisted" bucket needs translating.
    return _UNLISTED_LABEL[lang] if level == "unlisted" else level


def render_markdown(data: dict, lang: str = "en") -> str:
    if lang not in _LABELS:
        raise ValueError(f"Unsupported lang {lang!r}; choose one of {sorted(_LABELS)}")
    L = _LABELS[lang]

    length = data["length"]
    vocab = data["vocabulary"]
    grammar = data["grammar"]
    persuasive = data["informative_persuasive"]
    coherence = data["coherence"]

    lines = [
        L["length_header"],
        "",
        L["word_count"].format(n=length["word_count"]),
        "",
        L["sentence_count"].format(n=length["sentence_count"], avg=length["avg_sentence_length"]),
        "",
        L["assessment"].format(text=length["assessment"]),
        "",
        L["vocab_header"],
        "",
        L["overall_level"].format(level=vocab["overall_cefr"]),
        "",
        L["distribution"].format(
            text=", ".join(
                f"{_level_label(lvl, lang)} {pct}%" for lvl, pct in vocab["distribution"].items()
            )
        ),
        "",
        L["good_usage"],
    ]
    lines += [f'- "{w["word"]}" ({w["cefr"]})' for w in vocab["good_usage"]] or [L["none_found"]]
    lines += ["", L["upgrade_suggestions"]]
    lines += [
        f'- "{s["original"]}" -> "{s["upgraded"]}" ({s["cefr"]})'
        for s in vocab["upgrade_suggestions"]
    ]
    lines += [
        "",
        L["grammar_header"],
        "",
        L["accuracy"].format(text=grammar["accuracy"]),
        "",
        L["sentence_variety"].format(text=grammar["sentence_variety"]),
        "",
        L["corrections"],
    ]
    lines += [
        f'- "{c["original"]}" -> "{c["revised"]}" ({c["reason"]})'
        for c in grammar["corrections"]
    ] or [L["none_found"]]
    lines += [
        "",
        L["persuasive_header"],
        "",
        L["clarity"].format(text=persuasive["clarity_of_stance"]),
        "",
        L["depth"].format(text=persuasive["argumentation_depth"]),
        "",
        L["coherence_header"],
        "",
        L["transitions"].format(text=coherence["transitions"]),
        "",
        L["paragraph_structure"].format(text=coherence["paragraph_structure"]),
        "",
        L["readability"].format(
            fk=coherence["flesch_kincaid_grade"], cl=coherence["coleman_liau_index"]
        ),
        "",
    ]
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)


def render_html(data: dict, lang: str = "en") -> str:
    """Same content/labels as render_markdown, as an HTML fragment for the web
    UI. All essay-/model-derived text is escaped -- it's untrusted input."""
    if lang not in _LABELS:
        raise ValueError(f"Unsupported lang {lang!r}; choose one of {sorted(_LABELS)}")
    L = _LABELS[lang]
    e = html.escape

    def header(key: str) -> str:
        return f"<h3>{e(L[key].removeprefix('### '))}</h3>"

    def none_found() -> str:
        return f"<li>{e(L['none_found'].removeprefix('- '))}</li>"

    length = data["length"]
    vocab = data["vocabulary"]
    grammar = data["grammar"]
    persuasive = data["informative_persuasive"]
    coherence = data["coherence"]

    good_usage_items = "".join(
        f'<li>&quot;{e(w["word"])}&quot; ({e(w["cefr"])})</li>' for w in vocab["good_usage"]
    ) or none_found()

    upgrade_items = "".join(
        f'<li>&quot;{e(s["original"])}&quot; &rarr; &quot;{e(s["upgraded"])}&quot; ({e(s["cefr"])})</li>'
        for s in vocab["upgrade_suggestions"]
    )

    correction_items = "".join(
        f'<li>&quot;{e(c["original"])}&quot; &rarr; &quot;{e(c["revised"])}&quot; ({e(c["reason"])})</li>'
        for c in grammar["corrections"]
    ) or none_found()

    distribution_text = ", ".join(
        f"{_level_label(lvl, lang)} {pct}%" for lvl, pct in vocab["distribution"].items()
    )

    return f"""
<div class="card">
<section>
  {header("length_header")}
  <p>{e(L["word_count"].format(n=length["word_count"]))}</p>
  <p>{e(L["sentence_count"].format(n=length["sentence_count"], avg=length["avg_sentence_length"]))}</p>
  <p>{e(L["assessment"].format(text=length["assessment"]))}</p>
</section>
</div>
<div class="card">
<section>
  {header("vocab_header")}
  <p>{e(L["overall_level"].format(level=vocab["overall_cefr"]))}</p>
  <p>{e(L["distribution"].format(text=distribution_text))}</p>
  <p>{e(L["good_usage"])}</p>
  <ul>{good_usage_items}</ul>
  <p>{e(L["upgrade_suggestions"])}</p>
  <ul>{upgrade_items}</ul>
</section>
</div>
<div class="card">
<section>
  {header("grammar_header")}
  <p>{e(L["accuracy"].format(text=grammar["accuracy"]))}</p>
  <p>{e(L["sentence_variety"].format(text=grammar["sentence_variety"]))}</p>
  <p>{e(L["corrections"])}</p>
  <ul>{correction_items}</ul>
</section>
</div>
<div class="card">
<section>
  {header("persuasive_header")}
  <p>{e(L["clarity"].format(text=persuasive["clarity_of_stance"]))}</p>
  <p>{e(L["depth"].format(text=persuasive["argumentation_depth"]))}</p>
</section>
</div>
<div class="card">
<section>
  {header("coherence_header")}
  <p>{e(L["transitions"].format(text=coherence["transitions"]))}</p>
  <p>{e(L["paragraph_structure"].format(text=coherence["paragraph_structure"]))}</p>
  <p>{e(L["readability"].format(fk=coherence["flesch_kincaid_grade"], cl=coherence["coleman_liau_index"]))}</p>
</section>
</div>
"""
