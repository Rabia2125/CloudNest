
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId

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
# TRASH BLUEPRINT
# ==========================================

trash_bp = Blueprint(
    "trash",
    __name__,
    url_prefix="/trash"
)


# ==========================================
# TRASH HOME PAGE
# ==========================================

@trash_bp.route("/")
def trash_home():

    if "user_id" not in session:
        flash("Please sign in to access Trash.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    user_id = session.get("user_id")

    deleted_files = list(
        database.files.find({
            "user_id": user_id,
            "is_deleted": True
        }).sort("deleted_at", -1)
    )

    return render_template(
        "trash/trash.html",
        files=deleted_files,
        user_name=session.get("user_name", "User")
    )


# ==========================================
# RESTORE DELETED FILE
# ==========================================

@trash_bp.route("/restore/<file_id>", methods=["POST"])
def restore_file(file_id):

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    try:
        object_id = ObjectId(file_id)
    except (InvalidId, TypeError):
        flash("Invalid file reference.", "danger")
        return redirect(url_for("trash.trash_home"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    result = database.files.update_one(
        {
            "_id": object_id,
            "user_id": session.get("user_id"),
            "is_deleted": True
        },
        {
            "$set": {
                "is_deleted": False
            },
            "$unset": {
                "deleted_at": ""
            }
        }
    )

    if result.modified_count:
        flash("File restored successfully!", "success")
    else:
        flash("File could not be restored.", "warning")

    return redirect(url_for("trash.trash_home"))


# ==========================================
# PERMANENTLY DELETE FILE
# ==========================================

@trash_bp.route("/permanent-delete/<file_id>", methods=["POST"])
def permanent_delete(file_id):

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    try:
        object_id = ObjectId(file_id)
    except (InvalidId, TypeError):
        flash("Invalid file reference.", "danger")
        return redirect(url_for("trash.trash_home"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    file = database.files.find_one({
        "_id": object_id,
        "user_id": session.get("user_id"),
        "is_deleted": True
    })

    if file is None:
        flash("File not found in Trash.", "warning")
        return redirect(url_for("trash.trash_home"))

    # Delete the physical file
    import os

    file_path = file.get("file_path")

    if file_path and os.path.isfile(file_path):
        try:
            os.remove(file_path)
        except OSError:
            flash("Could not remove the stored file.", "danger")
            return redirect(url_for("trash.trash_home"))

    # Delete file metadata from MongoDB
    database.files.delete_one({
        "_id": object_id,
        "user_id": session.get("user_id"),
        "is_deleted": True
    })

    flash("File permanently deleted!", "success")

    return redirect(url_for("trash.trash_home"))


# ==========================================
# EMPTY TRASH
# ==========================================

@trash_bp.route("/empty", methods=["POST"])
def empty_trash():

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    user_id = session.get("user_id")

    deleted_files = list(
        database.files.find({
            "user_id": user_id,
            "is_deleted": True
        })
    )

    import os

    for file in deleted_files:
        file_path = file.get("file_path")

        if file_path and os.path.isfile(file_path):
            try:
                os.remove(file_path)
            except OSError:
                continue

    database.files.delete_many({
        "user_id": user_id,
        "is_deleted": True
    })

    flash("Trash emptied successfully!", "success")

    return redirect(url_for("trash.trash_home"))
