from gotchu.core.history import trim_history
from gotchu.core.models import AssistantMessage, SearchRequest, SearchResults, Turn, UserMessage

RESULTS = SearchResults(SearchRequest(), ())


def round_of(n: int) -> list[Turn]:
    return [UserMessage(f"q{n}"), RESULTS, AssistantMessage(f"a{n}")]


def test_short_history_is_unchanged() -> None:
    turns = round_of(1)
    assert trim_history(turns, 5) == turns


def test_keeps_last_turns_starting_on_a_shopper_message() -> None:
    turns = round_of(1) + round_of(2) + round_of(3)

    trimmed = trim_history(turns, 5)

    assert trimmed == round_of(3)


def test_current_message_is_never_cut() -> None:
    turns = [*round_of(1), UserMessage("now"), RESULTS, RESULTS]

    trimmed = trim_history(turns, 2)

    assert trimmed == [UserMessage("now"), RESULTS, RESULTS]
