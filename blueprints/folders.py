
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId

from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    session,
    flash,
    request
)

from database import get_database


folders_bp = Blueprint(
    "folders",
    __name__,
    url_prefix="/folders"
)


# ==================================
# FOLDER LIST
# ==================================

@folders_bp.route("/")
def my_folders():

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    user_id = session["user_id"]

    folders = list(
        database.folders.find({
            "user_id": user_id,
            "is_deleted": False
        }).sort("created_at", -1)
    )

    for folder in folders:
        folder["file_count"] = database.files.count_documents({
            "user_id": user_id,
            "folder_id": str(folder["_id"]),
            "is_deleted": False
        })

    return render_template(
        "folders/my_folders.html",
        folders=folders,
        user_name=session.get("user_name", "User")
    )


# ==================================
# CREATE FOLDER
# ==================================

@folders_bp.route("/create", methods=["POST"])
def create_folder():

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    folder_name = request.form.get("folder_name", "").strip()

    if not folder_name:
        flash("Please enter a folder name.", "warning")
        return redirect(url_for("folders.my_folders"))

    if len(folder_name) > 60:
        flash("Folder name cannot exceed 60 characters.", "warning")
        return redirect(url_for("folders.my_folders"))

    user_id = session["user_id"]

    existing_folder = database.folders.find_one({
        "user_id": user_id,
        "name": folder_name,
        "is_deleted": False
    })

    if existing_folder:
        flash("A folder with this name already exists.", "warning")
        return redirect(url_for("folders.my_folders"))

    database.folders.insert_one({
        "user_id": user_id,
        "name": folder_name,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
        "is_deleted": False
    })

    flash("Folder created successfully!", "success")

    return redirect(url_for("folders.my_folders"))


# ==================================
# OPEN FOLDER
# ==================================

@folders_bp.route("/<folder_id>")
def open_folder(folder_id):

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    try:
        folder_object_id = ObjectId(folder_id)
    except (InvalidId, TypeError):
        flash("Invalid folder.", "danger")
        return redirect(url_for("folders.my_folders"))

    folder = database.folders.find_one({
        "_id": folder_object_id,
        "user_id": session["user_id"],
        "is_deleted": False
    })

    if folder is None:
        flash("Folder not found.", "warning")
        return redirect(url_for("folders.my_folders"))

    files = list(
        database.files.find({
            "user_id": session["user_id"],
            "folder_id": str(folder_object_id),
            "is_deleted": False
        }).sort("uploaded_at", -1)
    )

    return render_template(
        "folders/folder_details.html",
        folder=folder,
        files=files,
        user_name=session.get("user_name", "User")
    )


# ==================================
# RENAME FOLDER
# ==================================

@folders_bp.route("/rename/<folder_id>", methods=["POST"])
def rename_folder(folder_id):

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    new_name = request.form.get("folder_name", "").strip()

    if not new_name or len(new_name) > 60:
        flash("Enter a valid folder name (maximum 60 characters).", "warning")
        return redirect(url_for("folders.my_folders"))

    try:
        folder_object_id = ObjectId(folder_id)
    except (InvalidId, TypeError):
        flash("Invalid folder.", "danger")
        return redirect(url_for("folders.my_folders"))

    user_id = session["user_id"]

    existing_folder = database.folders.find_one({
        "user_id": user_id,
        "name": new_name,
        "is_deleted": False,
        "_id": {"$ne": folder_object_id}
    })

    if existing_folder:
        flash("A folder with this name already exists.", "warning")
        return redirect(url_for("folders.my_folders"))

    result = database.folders.update_one(
        {
            "_id": folder_object_id,
            "user_id": user_id,
            "is_deleted": False
        },
        {
            "$set": {
                "name": new_name,
                "updated_at": datetime.now(timezone.utc)
            }
        }
    )

    if result.matched_count == 0:
        flash("Folder not found.", "warning")
    else:
        flash("Folder renamed successfully!", "success")

    return redirect(url_for("folders.my_folders"))


# ==================================
# DELETE FOLDER
# ==================================

@folders_bp.route("/delete/<folder_id>", methods=["POST"])
def delete_folder(folder_id):

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    try:
        folder_object_id = ObjectId(folder_id)
    except (InvalidId, TypeError):
        flash("Invalid folder.", "danger")
        return redirect(url_for("folders.my_folders"))

    user_id = session["user_id"]

    folder = database.folders.find_one({
        "_id": folder_object_id,
        "user_id": user_id,
        "is_deleted": False
    })

    if folder is None:
        flash("Folder not found.", "warning")
        return redirect(url_for("folders.my_folders"))

    # Move files inside the folder to the root level.
    database.files.update_many(
        {
            "user_id": user_id,
            "folder_id": str(folder_object_id),
            "is_deleted": False
        },
        {
            "$unset": {"folder_id": ""}
        }
    )

    # Soft-delete the folder.
    database.folders.update_one(
        {
            "_id": folder_object_id,
            "user_id": user_id
        },
        {
            "$set": {
                "is_deleted": True,
                "deleted_at": datetime.now(timezone.utc)
            }
        }
    )

    flash("Folder deleted successfully. Its files remain in My Files.", "success")

    return redirect(url_for("folders.my_folders"))
