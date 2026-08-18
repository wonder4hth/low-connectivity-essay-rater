import argparse
import sys
from pathlib import Path

from .feedback import (
    EssayTooShortError,
    FeedbackGenerationError,
    collect_feedback_data,
    render_json,
    render_markdown,
)
from .model import ModelUnavailableError


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Generate offline, structured writing feedback for a "
            "language-learning essay."
        )
    )
    parser.add_argument(
        "essay_file",
        nargs="?",
        help="Path to a plain-text essay. Reads from stdin if omitted.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help=(
            "Path to write the feedback report (default: <essay-name>-feedback.md "
            "or .json, or feedback.md/.json for stdin input)."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the report as JSON (schemas/feedback_schema.json) instead of Markdown.",
    )
    parser.add_argument(
        "--lang",
        choices=["en", "zh"],
        default="en",
        help=(
            "Language for labels and explanatory text (default: en). 'zh' gives "
            "Simplified Chinese explanations while keeping essay-quoted English "
            "phrases in English."
        ),
    )
    args = parser.parse_args()

    if args.essay_file:
        essay_path = Path(args.essay_file)
        essay_text = essay_path.read_text(encoding="utf-8")
        stem = essay_path.stem
    else:
        essay_text = sys.stdin.read()
        stem = "feedback"

    if not essay_text.strip():
        parser.error("No essay text provided.")

    try:
        data = collect_feedback_data(essay_text, lang=args.lang)
    except (EssayTooShortError, ModelUnavailableError, FeedbackGenerationError) as e:
        parser.error(str(e))
        return  # unreachable, parser.error exits; keeps type-checkers happy

    suffix = f".{args.lang}" if args.lang != "en" else ""
    if args.json:
        output_text = render_json(data)
        default_output = Path(f"{stem}-feedback{suffix}.json")
    else:
        output_text = render_markdown(data, lang=args.lang)
        default_output = Path(f"{stem}-feedback{suffix}.md")

    output_path = Path(args.output) if args.output else default_output
    output_path.write_text(output_text, encoding="utf-8")

    print(output_text)
    print(f"\nFeedback written to {output_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
