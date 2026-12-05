"""A count as the words a facts row or a caveat shows it with."""


def counted(count: int, noun: str, many: str | None = None) -> str:
    """The count with thousands separators and its noun; ``many`` is a plural
    that is not the noun with an s."""
    return f"{count:,} {noun}" if count == 1 else f"{count:,} {many or f'{noun}s'}"


_COUNTED_AS = {"sequence": "protein", "transcript": "gene"}


def counted_noun(record_type: str | None) -> str:
    """The noun the site counts that record type in; WDK counts a transcript
    answer in genes."""
    if not record_type:
        return "record"
    return _COUNTED_AS.get(record_type, record_type.replace("_", " "))


def counted_records(count: int, record_type: str | None) -> str:
    """The count in the noun the site counts that record type in."""
    return counted(count, counted_noun(record_type))


def counted_in(record_type: str | None) -> str:
    """The plural noun a count of that record type is read in."""
    return f"{counted_noun(record_type)}s"
