
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    session,
    flash
)

from database import get_database


# ==========================================
# RECENT FILES BLUEPRINT
# ==========================================

recent_bp = Blueprint(
    "recent",
    __name__,
    url_prefix="/recent"
)


# ==========================================
# RECENT FILES PAGE
# ==========================================

@recent_bp.route("/")
def recent_files():

    # Check login
    if "user_id" not in session:
        flash("Please sign in to access your recent files.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    # Check database connection
    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    user_id = session.get("user_id")

    # Get user's recently uploaded files
    files = list(
        database.files.find({
            "user_id": user_id,
            "is_deleted": False
        }).sort("uploaded_at", -1)
    )

    return render_template(
        "recent/recent_files.html",
        files=files,
        user_name=session.get("user_name", "User")
    )
