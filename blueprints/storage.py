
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
# STORAGE BLUEPRINT
# ==========================================

storage_bp = Blueprint(
    "storage",
    __name__,
    url_prefix="/storage"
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
# STORAGE DASHBOARD
# ==========================================

@storage_bp.route("/")
def storage_home():

    if "user_id" not in session:
        flash("Please sign in to access Storage.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    user_id = session.get("user_id")

    # Total storage capacity: 5 GB
    total_storage = 5 * 1024 ** 3

    # Get user's active files
    files = list(
        database.files.find({
            "user_id": user_id,
            "is_deleted": False
        })
    )

    # Calculate used storage
    used_storage = sum(
        file.get("file_size", 0)
        for file in files
    )

    # Calculate available storage
    available_storage = max(
        total_storage - used_storage,
        0
    )

    # Calculate accurate storage percentage
    storage_percentage = min(
        (used_storage / total_storage) * 100,
        100
    )

    # Preserve decimal precision
    precise_storage_percentage = (
        f"{storage_percentage:.10f}".rstrip("0").rstrip(".")
        if used_storage > 0
        else "0"
    )

    # ==========================================
    # FILE CATEGORIES
    # ==========================================

    categories = {
        "Images": ["png", "jpg", "jpeg", "gif", "webp"],
        "Documents": ["pdf", "doc", "docx", "txt"],
        "Spreadsheets": ["xls", "xlsx"],
        "Presentations": ["ppt", "pptx"],
        "Archives": ["zip"],
        "Others": []
    }

    known_extensions = [
        extension
        for extensions in categories.values()
        for extension in extensions
    ]

    category_data = []

    for category_name, extensions in categories.items():

        if category_name == "Others":

            category_files = [
                file for file in files
                if file.get("extension", "").lower()
                not in known_extensions
            ]

        else:

            category_files = [
                file for file in files
                if file.get("extension", "").lower() in extensions
            ]

        category_size = sum(
            file.get("file_size", 0)
            for file in category_files
        )

        category_percentage = (
            (category_size / used_storage) * 100
            if used_storage > 0
            else 0
        )

        category_data.append({
            "name": category_name,
            "count": len(category_files),
            "size": category_size,
            "percentage": category_percentage
        })

    # ==========================================
    # RENDER STORAGE PAGE
    # ==========================================

    return render_template(
        "storage/storage.html",
        user_name=session.get("user_name", "User"),
        total_storage=format_storage(total_storage),
        used_storage=format_storage(used_storage),
        available_storage=format_storage(available_storage),
        used_bytes=used_storage,
        total_bytes=total_storage,
        storage_percentage=precise_storage_percentage,
        total_files=len(files),
        category_data=category_data
    )
