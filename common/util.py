"""util.py -- small helpers."""


def bit(signal) -> int:
    """Read a 1-bit signal as 0/1. Before reset the DUT outputs are 'x'; treat that as 0."""
    v = signal.value
    return int(v) if v.is_resolvable else 0


def word(signal) -> int:
    """Read a multi-bit signal as an integer ('x' bits -> 0)."""
    v = signal.value
    return int(v) if v.is_resolvable else 0
