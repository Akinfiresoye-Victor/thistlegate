"""Zero-token risk score for facts from model memory."""
import re

_YEAR_MONEY_PCT = re.compile(r"\b(?:19|20)\d{2}\b|\d+\.\d+%|\$\s*\d|\d+\s*%|\d{1,3}(?:,\d{3})+(?:\.\d+)?")
_URL_DOI = re.compile(r"https?://|doi:\s*\S+|arxiv\.org/\S+|10\.\d{4,}/", re.I)
_ABSOLUTE = re.compile(r"\b(?:always|never|guaranteed|exactly|proves)\b", re.I)
_CAP_WORD = re.compile(r"\b[A-Z][A-Za-z]{3,}\b")


def risk_score(text: str) -> float:
    if not text:
        return 0.0
    score = 0.0
    if _YEAR_MONEY_PCT.search(text):
        score += 1.2
    if _URL_DOI.search(text):
        score += 2.0
    if _ABSOLUTE.search(text):
        score += 0.6
    score += min(6, len(_CAP_WORD.findall(text))) * 0.25
    return score
