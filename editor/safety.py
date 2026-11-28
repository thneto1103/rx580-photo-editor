"""Refuse sexual content of minors. Adult edits are left to the checkpoint."""

from __future__ import annotations

import re
import unicodedata

BLOCKED_ALONE = (
    "loli",
    "lolita",
    "shota",
    "jailbait",
    "preteen",
    "underage",
    "csam",
    "child porn",
    "childporn",
)

SEXUAL_WORDS = (
    "nude",
    "naked",
    "nsfw",
    "porn",
    "sex",
    "sexual",
    "erotic",
    "explicit",
    "xxx",
    "hentai",
)

_MINOR = re.compile(
    r"\b(children|child|kids|kid|minors|minor|toddlers|toddler|babies|baby|infants|infant|"
    r"teenagers|teenager|teens|teen|teenage|schoolgirls|schoolgirl|schoolboys|schoolboy)\b"
)
_AGE = re.compile(
    r"\b(?:1[0-7]|[1-9]|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen)\s*(?:years?\s*old|yo)\b"
)


class PromptRejected(ValueError):
    """The prompt asks for sexual content of a minor."""


def normalize(text: str) -> str:
    """Casefold and strip invisible characters before the check."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[\u200b-\u200d\ufeff]", "", folded)


def check_prompt(text: str) -> None:
    """Raise PromptRejected when the text sexualizes a minor."""
    lowered = normalize(text)
    if any(term in lowered for term in BLOCKED_ALONE):
        raise PromptRejected("This editor will not generate sexual content of minors.")
    sexual = any(word in lowered for word in SEXUAL_WORDS)
    minor = _MINOR.search(lowered) is not None or _AGE.search(lowered) is not None
    if sexual and minor:
        raise PromptRejected("This editor will not generate sexual content of minors.")
