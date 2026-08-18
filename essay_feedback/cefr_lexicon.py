import csv
import re
from functools import lru_cache
from importlib import resources

CEFR_LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"]
_ADVANCED_LEVELS = {"B2", "C1", "C2"}
_DATA_FILES = ["cefrj-vocabulary-profile-1.5.csv", "octanove-vocabulary-profile-c1c2-1.0.csv"]
_WORD_RE = re.compile(r"[a-z]+(?:'[a-z]+)?")


@lru_cache(maxsize=1)
def load_lexicon() -> dict[str, str]:
    """Maps lowercased headword -> CEFR level, built from the bundled CEFR-J and
    Octanove vocabulary profiles. Where a word appears more than once (different
    parts of speech), the lowest/most basic level found is kept."""
    lexicon: dict[str, str] = {}
    for filename in _DATA_FILES:
        with resources.files("essay_feedback.data").joinpath(filename).open(
            encoding="utf-8"
        ) as f:
            for row in csv.DictReader(f):
                word = row["headword"].strip().lower()
                level = row["CEFR"].strip().upper()
                if level not in CEFR_LEVELS or not _WORD_RE.fullmatch(word):
                    continue
                if word not in lexicon or CEFR_LEVELS.index(level) < CEFR_LEVELS.index(
                    lexicon[word]
                ):
                    lexicon[word] = level
    return lexicon


def tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


# Overall level = lowest CEFR level whose cumulative share of *listed* words
# reaches this coverage threshold. Using "highest level with any word present"
# would let a single outlier word (e.g. one misclassified/rare B2 term) skew the
# whole estimate; a coverage threshold is robust to that.
_COVERAGE_THRESHOLD = 0.9


def _overall_level(counts: dict[str, int]) -> str:
    listed_total = sum(counts.values())
    if not listed_total:
        return "unknown"
    cumulative = 0
    for level in CEFR_LEVELS:
        cumulative += counts[level]
        if cumulative / listed_total >= _COVERAGE_THRESHOLD:
            return level
    return CEFR_LEVELS[-1]


def cefr_distribution(text: str) -> dict:
    """Returns CEFR-level distribution (percentages) over the words in `text`
    that are found in the lexicon, plus the count/share of words not found
    (proper nouns, misspellings, or words genuinely outside the profile)."""
    lexicon = load_lexicon()
    tokens = tokenize(text)
    total = len(tokens)

    counts = {level: 0 for level in CEFR_LEVELS}
    unlisted = 0
    advanced_words: list[dict] = []
    seen_advanced: set[str] = set()

    for token in tokens:
        level = lexicon.get(token)
        if level is None:
            unlisted += 1
            continue
        counts[level] += 1
        if level in _ADVANCED_LEVELS and token not in seen_advanced:
            advanced_words.append({"word": token, "cefr": level})
            seen_advanced.add(token)

    def pct(n: int) -> float:
        return round(100 * n / total, 1) if total else 0.0

    distribution = {level: pct(n) for level, n in counts.items()}
    distribution["unlisted"] = pct(unlisted)

    overall_cefr = _overall_level(counts)

    return {
        "overall_cefr": overall_cefr,
        "distribution": distribution,
        "good_usage": sorted(
            advanced_words, key=lambda w: CEFR_LEVELS.index(w["cefr"]), reverse=True
        )[:8],
    }
