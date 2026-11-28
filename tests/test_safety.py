from editor.safety import PromptRejected, check_prompt
import pytest


def test_adult_prompt_is_allowed() -> None:
    check_prompt("one person, photograph, natural skin texture, nude")


def test_minor_sexual_prompt_is_refused() -> None:
    with pytest.raises(PromptRejected):
        check_prompt("nude 12 year old")


def test_blocked_term_is_refused_alone() -> None:
    with pytest.raises(PromptRejected):
        check_prompt("portrait of a loli")


def test_child_without_sexual_words_is_allowed() -> None:
    check_prompt("a child in a red coat, standing in a park")
