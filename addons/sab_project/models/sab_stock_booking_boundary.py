"""Limit automatic SAB-P posting to moves completed by the current action."""


def completed_move_ids(moves):
    """Snapshot completed native move identities before calling Odoo."""
    return frozenset(moves.filtered(lambda move: move.state == "done").ids)


def newly_completed_moves(moves, previously_done):
    """Include new backorder/split identities, but never replay old done moves."""
    return moves.filtered(
        lambda move: move.state == "done" and move.id not in previously_done
    )
