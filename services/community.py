from database.models import db, RewardEntry


def award_points(user_id, points, reason, reference_key):
    """Create a reward ledger entry once per completed handover action."""
    existing = RewardEntry.query.filter_by(reference_key=reference_key).first()
    if existing:
        return existing
    entry = RewardEntry(user_id=user_id, points=points, reason=reason, reference_key=reference_key)
    db.session.add(entry)
    return entry


def audit(admin_id, action, target_type, target_id, details=""):
    from database.models import AdminAuditLog
    db.session.add(AdminAuditLog(
        admin_id=admin_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        details=(details or "")[:500],
    ))
