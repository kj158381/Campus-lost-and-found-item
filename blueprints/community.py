import re
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, g, abort
from sqlalchemy import func
from config import LOCATIONS
from database.models import (
    db, User, Item, SavedItem, ItemFlag, VerificationRequest,
    RewardEntry, AdminAuditLog,
)
from utils.helpers import login_required, admin_required, safe_next
from services.community import audit
from services.assistant import answer_question
import os

bp = Blueprint("community", __name__)


@bp.route("/saved")
@login_required
def saved():
    rows = (SavedItem.query.filter_by(user_id=g.user.id)
            .order_by(SavedItem.created_at.desc()).all())
    return render_template("saved.html", items=[row.item for row in rows if row.item])


@bp.route("/items/<int:item_id>/save", methods=["POST"])
@login_required
def toggle_save(item_id):
    item = Item.query.get_or_404(item_id)
    row = SavedItem.query.filter_by(user_id=g.user.id, item_id=item.id).first()
    if row:
        db.session.delete(row)
        flash("Removed from your saved items.", "success")
    else:
        db.session.add(SavedItem(user_id=g.user.id, item_id=item.id))
        flash("Item saved to your list.", "success")
    db.session.commit()
    return redirect(safe_next(request.form.get("next"), url_for("community.saved")))


@bp.route("/campus-map")
@login_required
def campus_map():
    rows = (db.session.query(Item.location, func.count(Item.id))
            .filter(Item.status.in_(["open", "claimed"]))
            .group_by(Item.location).all())
    counts = {location: count for location, count in rows if location}
    areas = [{"name": name, "count": counts.get(name, 0)} for name in LOCATIONS]
    maximum = max([area["count"] for area in areas], default=1) or 1
    return render_template("campus_map.html", areas=areas, maximum=maximum,
                           total=sum(counts.values()))


@bp.route("/rewards")
@login_required
def rewards():
    points = db.session.query(func.coalesce(func.sum(RewardEntry.points), 0)).filter_by(user_id=g.user.id).scalar() or 0
    if points >= 100:
        badge, next_goal, progress_start = "Campus Champion", 250, 100
    elif points >= 50:
        badge, next_goal, progress_start = "Community Hero", 100, 50
    elif points >= 15:
        badge, next_goal, progress_start = "Helpful Member", 50, 15
    else:
        badge, next_goal, progress_start = "New Helper", 15, 0
    progress = min(100, int((points - progress_start) / max(1, next_goal - progress_start) * 100))
    entries = RewardEntry.query.filter_by(user_id=g.user.id).order_by(RewardEntry.created_at.desc()).limit(30).all()
    leaders = (db.session.query(User.name, func.sum(RewardEntry.points).label("points"))
               .join(RewardEntry, RewardEntry.user_id == User.id)
               .group_by(User.id, User.name)
               .order_by(func.sum(RewardEntry.points).desc()).limit(10).all())
    return render_template("rewards.html", points=points, badge=badge, next_goal=next_goal,
                           progress=progress, entries=entries, leaders=leaders)


@bp.route("/verification", methods=["GET", "POST"])
@login_required
def verification():
    current = (VerificationRequest.query.filter_by(user_id=g.user.id)
               .order_by(VerificationRequest.created_at.desc()).first())
    if request.method == "POST":
        if current and current.status in ("pending", "approved"):
            flash("You already have an active or approved verification request.", "error")
            return redirect(url_for("community.verification"))
        email = request.form.get("campus_email", "").strip().lower()
        department = request.form.get("department", "").strip()[:80]
        note = request.form.get("note", "").strip()[:500]
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            flash("Enter a valid college email address.", "error")
        else:
            db.session.add(VerificationRequest(
                user_id=g.user.id, campus_email=email, department=department, note=note
            ))
            db.session.commit()
            flash("Verification request submitted for admin review.", "success")
            return redirect(url_for("community.verification"))
    current = (VerificationRequest.query.filter_by(user_id=g.user.id)
               .order_by(VerificationRequest.created_at.desc()).first())
    return render_template("verification.html", current=current)


@bp.route("/items/<int:item_id>/flag", methods=["POST"])
@login_required
def flag_item(item_id):
    item = Item.query.get_or_404(item_id)
    if item.user_id == g.user.id:
        abort(400)
    reason = request.form.get("reason", "")
    allowed = {"spam", "duplicate", "inappropriate", "incorrect", "other"}
    if reason not in allowed:
        flash("Choose a valid report reason.", "error")
    elif ItemFlag.query.filter_by(item_id=item.id, reporter_id=g.user.id, status="open").first():
        flash("You already reported this listing. The moderation team will review it.", "info")
    else:
        db.session.add(ItemFlag(
            item_id=item.id, reporter_id=g.user.id, reason=reason,
            details=request.form.get("details", "").strip()[:500]
        ))
        db.session.commit()
        flash("Thank you. Your report was sent to the moderation team.", "success")
    return redirect(url_for("items.detail", item_id=item.id))


@bp.route("/admin/moderation")
@admin_required
def admin_moderation():
    flags = ItemFlag.query.filter_by(status="open").order_by(ItemFlag.created_at.asc()).limit(200).all()
    return render_template("admin/moderation.html", flags=flags)


@bp.route("/admin/moderation/<int:flag_id>/<decision>", methods=["POST"])
@admin_required
def decide_flag(flag_id, decision):
    flag = ItemFlag.query.get_or_404(flag_id)
    if decision not in ("reviewed", "dismissed"):
        abort(400)
    if flag.status == "open":
        flag.status = decision
        flag.reviewed_at = datetime.utcnow()
        audit(g.user.id, "listing_flag_" + decision, "item", flag.item_id,
              "Flag #" + str(flag.id) + " · " + flag.reason)
        db.session.commit()
    flash("Moderation decision saved.", "success")
    return redirect(url_for("community.admin_moderation"))


@bp.route("/admin/verification")
@admin_required
def admin_verification():
    requests = (VerificationRequest.query.filter_by(status="pending")
                .order_by(VerificationRequest.created_at.asc()).limit(200).all())
    return render_template("admin/verification.html", requests=requests)


@bp.route("/admin/verification/<int:request_id>/<decision>", methods=["POST"])
@admin_required
def decide_verification(request_id, decision):
    entry = VerificationRequest.query.get_or_404(request_id)
    if decision not in ("approved", "rejected"):
        abort(400)
    if entry.status == "pending":
        entry.status = decision
        entry.reviewed_at = datetime.utcnow()
        entry.reviewed_by = g.user.id
        audit(g.user.id, "verification_" + decision, "verification_request", entry.id,
              "Account: " + entry.user.email)
        db.session.commit()
    flash("Verification decision saved.", "success")
    return redirect(url_for("community.admin_verification"))


@bp.route("/admin/audit")
@admin_required
def admin_audit():
    logs = AdminAuditLog.query.order_by(AdminAuditLog.created_at.desc()).limit(200).all()
    return render_template("admin/audit.html", logs=logs)


@bp.route("/assistant")
@login_required
def assistant():
    return render_template("assistant.html", ai_enabled=bool(os.environ.get("GEMINI_API_KEY")))


@bp.route("/api/assistant", methods=["POST"])
@login_required
def assistant_api():
    payload = request.get_json(silent=True) or {}
    question = payload.get("question", "")
    if not isinstance(question, str):
        return jsonify(error="Enter a text question."), 400
    question = question.strip()
    if len(question) < 3 or len(question) > 500:
        return jsonify(error="Ask a question between 3 and 500 characters."), 400
    answer, mode = answer_question(question)
    return jsonify(answer=answer, mode=mode)
