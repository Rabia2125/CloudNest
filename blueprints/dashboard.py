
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
# DASHBOARD BLUEPRINT
# ==========================================

dashboard_bp = Blueprint(
    "dashboard",
    __name__,
    url_prefix="/dashboard"
)


# ==========================================
# STORAGE FORMATTER
# ==========================================

def format_storage(size):

    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.3f} GB"

    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.2f} MB"

    if size >= 1024:
        return f"{size / 1024:.2f} KB"

    return f"{size} Bytes"


# ==========================================
# DASHBOARD HOME
# ==========================================

@dashboard_bp.route("/")
def home():

    if "user_id" not in session:
        flash("Please sign in to access your dashboard.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("auth.login"))

    user_id = session.get("user_id")

    # ======================================
    # GET USER FILES
    # ======================================

    files = list(
        database.files.find({
            "user_id": user_id,
            "is_deleted": False
        }).sort("uploaded_at", -1)
    )

    # ======================================
    # GET USER FOLDERS
    # ======================================

    total_folders = database.folders.count_documents({
        "user_id": user_id,
        "is_deleted": False
    })

    # ======================================
    # STORAGE CALCULATIONS
    # ======================================

    total_storage = 5 * 1024 ** 3

    used_storage = sum(
        file.get("file_size", 0)
        for file in files
    )

    available_storage = max(
        total_storage - used_storage,
        0
    )

    storage_percentage = min(
        (used_storage / total_storage) * 100,
        100
    )

    # ======================================
    # RECENT FILES
    # ======================================

    recent_files = files[:5]

    # ======================================
    # RENDER DASHBOARD
    # ======================================

    return render_template(
        "dashboard/dashboard.html",

        user_name=session.get("user_name", "User"),

        total_files=len(files),
        total_folders=total_folders,

        used_storage=format_storage(used_storage),
        available_storage=format_storage(available_storage),
        total_storage=format_storage(total_storage),

        used_bytes=used_storage,
        total_bytes=total_storage,

        storage_percentage=round(storage_percentage, 2),

        recent_files=recent_files
    )
