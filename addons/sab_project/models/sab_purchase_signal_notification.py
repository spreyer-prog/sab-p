"""Pure recipient routing for an internal, revision-bound article request."""


def notification_plan(required_role, candidates):
    """Return partner -> purpose; candidates are trusted, company-filtered users.

    Each candidate is (partner_id, manager, director, has_email). A person
    eligible for both roles receives only one message, with decision priority.
    No caller-provided addresses or roles are accepted by the ORM entry point.
    """
    if required_role not in ('purchasing_manager', 'management'):
        raise ValueError('Unbekannte Artikelfreigaberolle')
    plan = {}
    for partner_id, manager, director, has_email in candidates:
        if not partner_id or not has_email:
            continue
        if director or (manager and required_role == 'purchasing_manager'):
            plan[partner_id] = 'decision'
        elif manager:
            plan.setdefault(partner_id, 'information')
    return plan
