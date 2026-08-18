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
from .text_metrics import MAX_WORDS, MIN_WORDS

app = Flask(__name__)

# In-memory store keyed by a short id, just so the download links work without
# a database. This is a single-user local tool -- no persistence needed beyond
# the current process's lifetime.
_REPORTS: dict[str, dict] = {}

_MISSING_ESSAY = {
    "en": "Please paste or upload an essay.",
    "zh": "请粘贴或上传作文内容。",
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
    except EssayTooShortError as e:
        return render_template(
            "index.html",
            lang=lang,
            min_words=MIN_WORDS,
            max_words=MAX_WORDS,
            error=str(e),
            essay_text=essay_text,
        ), 400
    except (ModelUnavailableError, FeedbackGenerationError) as e:
        return render_template(
            "index.html",
            lang=lang,
            min_words=MIN_WORDS,
            max_words=MAX_WORDS,
            error=str(e),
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
