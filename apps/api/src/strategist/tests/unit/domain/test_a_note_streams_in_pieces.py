from strategist.domain.reply_note import NoteStream, render_note
from strategist.domain.turn_facts import SourceFact, TurnFacts

_URL = "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_1315100"
_READ = TurnFacts(
    sources=[SourceFact(url=_URL, record_id="PF3D7_1315100", product="PK9")],
)
_NOTE = (
    "Start with [record:PF3D7_1315100], a kinase.\n\n"
    "Compare it with [record:PF3D7_9999999] and\t[record:PF3D7_1315100]."
)


def _streamed(note: str, size: int) -> list[str]:
    stream = NoteStream()
    shown = [
        stream.grow(note[at : at + size], _READ) for at in range(0, len(note), size)
    ]
    return [*shown, stream.rest(_READ)]


def test_a_note_streamed_in_any_pieces_renders_as_the_whole_note() -> None:
    whole = render_note(_NOTE, _READ)

    assert {"".join(_streamed(_NOTE, size)) for size in range(1, len(_NOTE) + 1)} == {
        whole
    }


def test_a_reference_is_held_until_it_closes() -> None:
    stream = NoteStream()

    assert [
        stream.grow("See [rec", _READ),
        stream.grow("ord:PF3D7_1315", _READ),
        stream.grow("100] now", _READ),
    ] == ["See", "", f" [PF3D7_1315100]({_URL}) now"]


def test_a_closed_non_record_bracket_or_link_is_not_held() -> None:
    stream = NoteStream()

    assert stream.grow("a [note] [plain](https://example.org)", _READ) == (
        "a [note] [plain](https://example.org)"
    )


def test_an_unclosed_bracket_flushes_at_a_newline() -> None:
    stream = NoteStream()

    assert stream.grow("a [x\nb", _READ) == "a [x\nb"


def test_the_stream_keeps_the_text_it_was_given() -> None:
    stream = NoteStream()
    stream.grow("Start [record:", _READ)
    stream.grow("PF3D7_1315100]", _READ)

    assert stream.written == "Start [record:PF3D7_1315100]"


def test_a_wrapped_record_link_streamed_in_any_pieces_renders_once() -> None:
    note = (
        "Pfs25 ([record:PF3D7_1315100](https://example.org/gene/PF3D7_1315100)), "
        "plus [record:PF3D7_9999999](https://example.org/item_(1)) and "
        "[record:PF3D7_1315100] (kept)."
    )
    whole = render_note(note, _READ)

    assert {"".join(_streamed(note, size)) for size in range(1, len(note) + 1)} == {
        whole
    }


def test_a_split_between_reference_and_link_destination_is_held() -> None:
    stream = NoteStream()

    parts = [
        stream.grow("([record:PF3D7_1315100]", _READ),
        stream.grow("(https://example.org/gene/PF3D7_1315100))", _READ),
        stream.rest(_READ),
    ]

    assert "".join(parts) == f"([PF3D7_1315100]({_URL}))"


def test_a_record_destination_link_streamed_in_any_pieces_renders_the_same() -> None:
    note = (
        "**Lead:** [H sapiens Transcriptome (v1)](record:PF3D7_1315100) and "
        "[Other](record:PF3D7_9999999), not ![img](record:PF3D7_1315100) or "
        "[plain](https://example.org)."
    )
    whole = render_note(note, _READ)

    assert {"".join(_streamed(note, size)) for size in range(1, len(note) + 1)} == {
        whole
    }


def test_a_split_between_label_and_record_destination_is_held() -> None:
    stream = NoteStream()

    parts = [
        stream.grow("See [Pfs25]", _READ),
        stream.grow("(record:PF3D7_1315100).", _READ),
        stream.rest(_READ),
    ]

    assert "".join(parts) == f"See [Pfs25]({_URL})."
