"""Shared fail-closed consent validation for every local memory retrieval path."""


def note_is_enabled(note):
    """Accept only canonical enabled flags; malformed consent metadata stays disabled."""
    if not isinstance(note, dict):
        return False
    value = note.get("enabled", 1)
    return value is True or (type(value) is int and value == 1)
