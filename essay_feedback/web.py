import uuid
from io import BytesIO

from flask import Flask, render_template, request, send_file

from .feedback import (
    EssayTooShortError,
    FeedbackGenerationError,
    collect_feedback_data,
    render_html,
    render_json,
    render_markdown,
)
from .model import ModelUnavailableError
from .text_metrics import MAX_WORDS, MIN_WORDS, length_metrics

app = Flask(__name__)

# In-memory store keyed by a short id, just so the download links work without
# a database. This is a single-user local tool -- no persistence needed beyond
# the current process's lifetime.
_REPORTS: dict[str, dict] = {}

_MISSING_ESSAY = {
    "en": "Please paste or upload an essay.",
    "zh": "请粘贴或上传作文内容。",
}

# User-facing messages for the exceptions collect_feedback_data() can raise.
# Kept separate from the exceptions' own str(e) (which stays technical, for
# the CLI's benefit) -- a language learner shouldn't see a jsonschema trace.
_ESSAY_TOO_SHORT = {
    "en": "This essay is too short for meaningful analysis ({word_count} words found, "
    "{min_words} required). Try pasting a fuller essay.",
    "zh": "作文太短，无法进行有效分析(检测到 {word_count} 词，至少需要 {min_words} 词)。"
    "请粘贴更完整的作文。",
}
_MODEL_UNAVAILABLE = {
    "en": "Could not reach the local model. Make sure Ollama is running and the "
    "model is downloaded, then try again.",
    "zh": "无法连接本地模型。请确认 Ollama 正在运行且模型已下载，然后重试。",
}
_GENERATION_FAILED = {
    "en": "The local model couldn't produce a valid response for this essay after "
    "several tries. This can happen with very short or unusual input -- try "
    "again, or paste a fuller essay.",
    "zh": "本地模型多次尝试后仍未能为这篇作文生成有效结果。内容过短或不常见时容易出现这种"
    "情况——请重试，或粘贴更完整的作文。",
}


@app.get("/")
def index():
    return render_template("index.html", lang="zh", min_words=MIN_WORDS, max_words=MAX_WORDS)


@app.post("/analyze")
def analyze():
    lang = request.form.get("lang", "zh")
    if lang not in ("en", "zh"):
        lang = "zh"

    essay_text = request.form.get("essay_text", "").strip()
    uploaded = request.files.get("essay_file")
    if uploaded and uploaded.filename:
        essay_text = uploaded.read().decode("utf-8", errors="replace").strip()

    if not essay_text:
        return render_template(
            "index.html",
            lang=lang,
            min_words=MIN_WORDS,
            max_words=MAX_WORDS,
            error=_MISSING_ESSAY[lang],
        ), 400

    try:
        data = collect_feedback_data(essay_text, lang=lang)
    except EssayTooShortError:
        word_count = length_metrics(essay_text, lang=lang)["word_count"]
        return render_template(
            "index.html",
            lang=lang,
            min_words=MIN_WORDS,
            max_words=MAX_WORDS,
            error=_ESSAY_TOO_SHORT[lang].format(word_count=word_count, min_words=MIN_WORDS),
            essay_text=essay_text,
        ), 400
    except ModelUnavailableError:
        return render_template(
            "index.html",
            lang=lang,
            min_words=MIN_WORDS,
            max_words=MAX_WORDS,
            error=_MODEL_UNAVAILABLE[lang],
            essay_text=essay_text,
        ), 503
    except FeedbackGenerationError:
        return render_template(
            "index.html",
            lang=lang,
            min_words=MIN_WORDS,
            max_words=MAX_WORDS,
            error=_GENERATION_FAILED[lang],
            essay_text=essay_text,
        ), 503

    report_id = uuid.uuid4().hex[:8]
    _REPORTS[report_id] = {"data": data, "lang": lang}

    return render_template(
        "result.html",
        lang=lang,
        report_html=render_html(data, lang=lang),
        report_id=report_id,
    )


@app.get("/download/<report_id>.<fmt>")
def download(report_id: str, fmt: str):
    entry = _REPORTS.get(report_id)
    if not entry:
        return "Not found", 404
    data, lang = entry["data"], entry["lang"]

    if fmt == "md":
        content, mimetype = render_markdown(data, lang=lang), "text/markdown"
    elif fmt == "json":
        content, mimetype = render_json(data), "application/json"
    else:
        return "Unsupported format", 400

    return send_file(
        BytesIO(content.encode("utf-8")),
        mimetype=mimetype,
        as_attachment=True,
        download_name=f"feedback-{report_id}.{fmt}",
    )


def main() -> None:
    # 127.0.0.1 only -- this is a local, offline-first tool, not a service
    # meant to be reachable from the network.
    app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()
