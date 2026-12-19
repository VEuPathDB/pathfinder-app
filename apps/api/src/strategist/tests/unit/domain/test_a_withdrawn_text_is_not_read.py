from strategist.domain.withdrawn_text import ShownText, is_withdrawn, withdrawn_metadata

_PROVIDER = {"pydantic_ai": {"id": "msg_1"}}


def test_a_withdrawn_mark_keeps_the_metadata_beside_it() -> None:
    marked = withdrawn_metadata(_PROVIDER)

    assert (marked["pydantic_ai"], is_withdrawn(marked)) == ({"id": "msg_1"}, True)


def test_metadata_without_the_mark_is_not_withdrawn() -> None:
    assert [is_withdrawn(_PROVIDER), is_withdrawn(None)] == [False, False]


def test_the_shown_text_joins_each_part_and_leaves_out_a_withdrawn_one() -> None:
    shown = ShownText()
    for kind, part, delta in [
        ("text-start", "draft", ""),
        ("text-delta", "draft", "Let me "),
        ("text-start", "reply", ""),
        ("text-delta", "reply", "The answer "),
        ("text-delta", "draft", "check."),
        ("text-delta", "reply", "is 42."),
    ]:
        shown.read(kind, part, delta, None)
    shown.read("text-end", "draft", "", withdrawn_metadata(None))
    shown.read("text-end", "reply", "", _PROVIDER)

    assert shown.text() == "The answer is 42."


def test_the_shown_text_separates_distinct_parts_without_double_spaces() -> None:
    shown = ShownText()
    shown.read("text-start", "reply-1", "", None)
    shown.read("text-delta", "reply-1", "Per-sample sums.  ", None)
    shown.read("text-end", "reply-1", "", _PROVIDER)
    shown.read("text-start", "empty", "", None)
    shown.read("text-delta", "empty", "   ", None)
    shown.read("text-end", "empty", "", _PROVIDER)
    shown.read("text-start", "reply-2", "", None)
    shown.read("text-delta", "reply-2", " Thanks -- your link worked.", None)
    shown.read("text-end", "reply-2", "", _PROVIDER)

    assert shown.text() == "Per-sample sums.\n\nThanks -- your link worked."
