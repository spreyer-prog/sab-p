"""Transient receipt undo history in stable native purchase-line identities."""


def normalize_skip_history(history, skipped_rows):
    """Keep original undo batches, even after the visible rows are regrouped.

    skipped_rows maps transient row IDs to currently deferred native PO line IDs.
    Old dialogs stored transient row IDs rather than batches; accept those only
    while the original row still exists. Do not invent chronology for older,
    untracked deferrals. A native ID can occur in at most one surviving batch.
    """
    active = {key for members in skipped_rows.values() for key in members}
    seen = set()
    result = []
    for event in reversed(history or []):
        members = skipped_rows.get(event, ()) if type(event) is int else event
        if not isinstance(members, (list, tuple, set)):
            continue
        batch = sorted({key for key in members if type(key) is int and key > 0}
                       & active - seen)
        if batch:
            result.append(batch)
            seen.update(batch)
    return list(reversed(result))


def undo_skip_selection(history, skipped_rows):
    """Return the visible row IDs and whether an exact undo needs split view."""
    current = normalize_skip_history(history, skipped_rows)
    if not current:
        return [], False
    last = set(current[-1])
    touched = [(row_id, set(members)) for row_id, members in skipped_rows.items()
               if last.intersection(members)]
    return [row_id for row_id, _ in touched], any(members - last for _, members in touched)
