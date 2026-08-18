import json

# Word count, sentence stats, readability indices, and the CEFR vocabulary
# distribution/"good usage" list are all computed deterministically in
# text_metrics.py / cefr_lexicon.py -- not asked of the model. The model is only
# responsible for the genuinely qualitative judgments below.

_JSON_SHAPE = """{
  "vocabulary": {
    "upgrade_suggestions": [
      {"original": "<phrase from the essay>", "upgraded": "<stronger phrase>", "cefr": "<one of A1/A2/B1/B2/C1/C2>"}
    ]
  },
  "grammar": {
    "accuracy": "<brief accuracy assessment -- never empty>",
    "sentence_variety": "<brief comment on sentence structure variety -- never empty>",
    "corrections": [
      {"original": "<original text>", "revised": "<corrected/refined text>", "reason": "<why>"}
    ]
  },
  "informative_persuasive": {
    "clarity_of_stance": "<assessment>",
    "argumentation_depth": "<assessment>"
  },
  "coherence": {
    "transitions": "<assessment of logical connectors used>",
    "paragraph_structure": "<breakdown of the essay's logical structure>"
  }
}"""

# A concrete filled-in example is far more reliable than prose instructions for
# getting a small (3B) local model to consistently switch language -- telling it
# "write in Chinese" is often only partially followed; showing it a real Chinese
# example output makes the requirement concrete.
_ZH_EXAMPLE = """Example output for a different essay, showing the required style \
(Chinese prose, English phrases untouched, every field filled in, real CEFR codes only):

{
  "vocabulary": {
    "upgrade_suggestions": [
      {"original": "very good", "upgraded": "exceptionally effective", "cefr": "C1"}
    ]
  },
  "grammar": {
    "accuracy": "整体语法基本正确,只有个别小错误。",
    "sentence_variety": "句式比较单一,建议多用从句或分词结构增加变化。",
    "corrections": [
      {"original": "I very like it", "revised": "I like it very much", "reason": "very 不能直接修饰动词,应放在句末或改用 really"}
    ]
  },
  "informative_persuasive": {
    "clarity_of_stance": "作者的立场表达清楚,读者能明确理解其观点。",
    "argumentation_depth": "论证较为表面,建议补充具体例子或数据支撑观点。"
  },
  "coherence": {
    "transitions": "过渡词使用较少,段落之间的逻辑关系不够明显。",
    "paragraph_structure": "全文分为三段,整体结构清晰,但第二段稍显冗长。"
  }
}"""

SYSTEM_PROMPTS = {
    "en": f"""You are a writing feedback assistant for language learners preparing \
for standardized exams (e.g. Gaokao, CET-4/6, TOEFL, IELTS).

You will receive the essay text plus pre-computed metrics (overall CEFR level, \
readability scores) as context. Using these, respond with ONLY a single JSON \
object (no prose, no markdown fences) matching exactly this shape:

{_JSON_SHAPE}

Provide 2-5 items for "upgrade_suggestions" and 0-5 items for "corrections" (omit \
"corrections" entries only if the essay truly has no grammar issues). Every other \
field must be filled in with a real, non-empty assessment -- never leave a field \
blank. Output must be valid JSON and nothing else.
""",
    "zh": f"""You are a writing feedback assistant helping a Simplified-Chinese-speaking \
learner (around CEFR B1) prepare for standardized English exams (e.g. Gaokao, \
CET-4/6, TOEFL, IELTS). The learner may struggle to read feedback written in \
English, so explanations must be in Simplified Chinese.

You will receive the essay text plus pre-computed metrics (overall CEFR level, \
readability scores) as context. Using these, respond with ONLY a single JSON \
object (no prose, no markdown fences) matching exactly this shape:

{_JSON_SHAPE}

Language rule -- this is important and applies to EVERY prose field: "accuracy", \
"sentence_variety", "reason", "clarity_of_stance", "argumentation_depth", \
"transitions", "paragraph_structure" MUST be written entirely in Simplified \
Chinese. Do not write these fields in English, even partially. The exception is \
"original", "upgraded", and "revised" -- the essay itself is in English, so \
those three fields stay in English (the learner needs to see the literal English \
phrases). "cefr" fields must be exactly one of A1/A2/B1/B2/C1/C2 -- never invent \
a level like "B1.5".

Common mistake to avoid: do NOT translate "original", "upgraded", or "revised" \
into Chinese. For example, if the essay says "very good", a correct upgrade is \
{{"original": "very good", "upgraded": "exceptionally effective", "cefr": "C1"}} \
-- NOT {{"original": "very good", "upgraded": "非常有效", "cefr": "C1"}}. The upgraded/revised \
phrase must still be English, just better English.

{_ZH_EXAMPLE}

Every field must be filled in with a real, non-empty assessment in the correct \
language -- never leave a field blank or write it in English. Provide 2-5 items \
for "upgrade_suggestions" and 0-5 items for "corrections". Output must be valid \
JSON and nothing else.
""",
}


def build_context(essay_text: str, overall_cefr: str, readability: dict) -> str:
    context = {
        "essay": essay_text,
        "precomputed_overall_cefr_level": overall_cefr,
        "precomputed_readability": readability,
    }
    return json.dumps(context, ensure_ascii=False)
