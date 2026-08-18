import textstat

MIN_WORDS = 20
MAX_WORDS = 1000

# Typical target range for standard exam essays (e.g. IELTS Task 2, Gaokao).
TARGET_MIN_WORDS = 150
TARGET_MAX_WORDS = 250

_ASSESSMENT_TEMPLATES = {
    "en": {
        "below": (
            "Below the typical {min}-{max} word target for standard exam essays. "
            "Consider expanding on examples to strengthen the argument."
        ),
        "above": (
            "Above the typical {min}-{max} word target for standard exam essays. "
            "Check the essay stays focused and doesn't pad content."
        ),
        "within": "Within the typical target range for standard exam essays.",
    },
    "zh": {
        "below": (
            "低于标准考试作文的常见篇幅要求({min}-{max} 词)。"
            "建议补充具体例子,让论证更充分。"
        ),
        "above": (
            "超过了标准考试作文的常见篇幅要求({min}-{max} 词)。"
            "请检查内容是否切题,避免堆砌无关内容。"
        ),
        "within": "篇幅在标准考试作文的常见范围内。",
    },
}


def length_metrics(text: str, lang: str = "en") -> dict:
    word_count = textstat.lexicon_count(text)
    sentence_count = textstat.sentence_count(text)
    avg_sentence_length = round(word_count / sentence_count, 1) if sentence_count else 0.0

    templates = _ASSESSMENT_TEMPLATES[lang]
    if word_count < TARGET_MIN_WORDS:
        assessment = templates["below"].format(min=TARGET_MIN_WORDS, max=TARGET_MAX_WORDS)
    elif word_count > TARGET_MAX_WORDS:
        assessment = templates["above"].format(min=TARGET_MIN_WORDS, max=TARGET_MAX_WORDS)
    else:
        assessment = templates["within"]

    return {
        "word_count": word_count,
        "sentence_count": sentence_count,
        "avg_sentence_length": avg_sentence_length,
        "assessment": assessment,
    }


def readability_metrics(text: str) -> dict:
    return {
        "flesch_kincaid_grade": round(textstat.flesch_kincaid_grade(text), 1),
        "coleman_liau_index": round(textstat.coleman_liau_index(text), 1),
    }
