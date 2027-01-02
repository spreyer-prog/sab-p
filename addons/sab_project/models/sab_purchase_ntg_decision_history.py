"""Append-only reassessments of an existing commercial nonbilling decision."""
from copy import deepcopy


_KEYS = {'reason', 'actor_id', 'actor_name', 'decided_at', 'snapshot'}


def _nonempty_text(value):
    return isinstance(value, str) and bool(value.strip())


def _valid_snapshot(value):
    return isinstance(value, list) and bool(value) and all(
        isinstance(row, list) and bool(row) and type(row[0]) is int and row[0] > 0
        for row in value)


def _validated_history(history):
    if history is None or history is False:
        return []
    if not isinstance(history, list):
        raise ValueError('Ungültiger Nachtragsentscheidungsverlauf.')
    for entry in history:
        if (not isinstance(entry, dict) or set(entry) != _KEYS
                or type(entry['actor_id']) is not int or entry['actor_id'] <= 0
                or not all(_nonempty_text(entry[key]) for key in ('reason', 'actor_name', 'decided_at'))
                or not _valid_snapshot(entry['snapshot'])):
            raise ValueError('Ungültiger Nachtragsentscheidungsverlauf.')
    return history


def effective_no_bill_snapshot(initial, history):
    """The latest explicit decision alone is authoritative for this review."""
    if not _valid_snapshot(initial):
        raise ValueError('Ursprünglicher Nachtragsentscheidungsstand fehlt.')
    entries = _validated_history(history)
    return entries[-1]['snapshot'] if entries else initial


def append_no_bill_reassessment(initial, history, snapshot, reason, actor_id, actor_name, decided_at):
    previous = effective_no_bill_snapshot(initial, history)
    if snapshot == previous:
        raise ValueError('Dieser Materialstand ist bereits entschieden.')
    entry = dict(reason=reason, actor_id=actor_id, actor_name=actor_name,
                 decided_at=decided_at, snapshot=snapshot)
    entries = _validated_history(history)
    _validated_history([entry])
    # Never overwrite the first decision or mutate cached JSON values.
    return deepcopy([*entries, entry])


def describe_no_bill_reassessments(history):
    entries = _validated_history(history)
    return '\n\n'.join(
        '%s | %s (ID %s)\n%s\nMaterialpositionen: %s' % (
            row['decided_at'], row['actor_name'], row['actor_id'], row['reason'],
            ', '.join(str(source[0]) for source in row['snapshot']))
        for row in entries)
