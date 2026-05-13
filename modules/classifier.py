import re


WORD_PATTERN = re.compile(r"^[A-Za-z]+(?:[-'][A-Za-z]+)*$")
WORD_TOKEN_PATTERN = re.compile(r"[A-Za-z]+(?:[-'][A-Za-z]+)*")
SENTENCE_END_PATTERN = re.compile(r"[.!?;。！？；]$")


def classify_text(text: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return "sentence"

    if " " not in cleaned and WORD_PATTERN.fullmatch(cleaned):
        return "word"

    tokens = WORD_TOKEN_PATTERN.findall(cleaned)
    if 2 <= len(tokens) <= 5 and not SENTENCE_END_PATTERN.search(cleaned):
        return "phrase"

    return "sentence"
