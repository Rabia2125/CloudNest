
import os
from datetime import datetime, timezone
from uuid import uuid4

from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    session,
    flash,
    request,
    current_app,
    send_file
)

from werkzeug.utils import secure_filename
from bson import ObjectId
from bson.errors import InvalidId

from database import get_database


# ==========================================
# FILES BLUEPRINT
# ==========================================

files_bp = Blueprint(
    "files",
    __name__,
    url_prefix="/files"
)


# ==========================================
# CHECK ALLOWED FILE EXTENSION
# ==========================================

def allowed_file(filename):

    if "." not in filename:
        return False

    extension = filename.rsplit(".", 1)[1].lower()

    return extension in current_app.config["ALLOWED_EXTENSIONS"]


# ==========================================
# MY FILES
# ==========================================

@files_bp.route("/")
def my_files():

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("auth.login"))

    user_id = session["user_id"]

    files = list(
        database.files.find({
            "user_id": user_id,
            "is_deleted": False
        }).sort("uploaded_at", -1)
    )

    folders = list(
        database.folders.find({
            "user_id": user_id,
            "is_deleted": False
        }).sort("name", 1)
    )

    return render_template(
        "files/my_files.html",
        files=files,
        folders=folders
    )


# ==========================================
# UPLOAD FILE
# ==========================================

@files_bp.route("/upload", methods=["POST"])
def upload_file():

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("files.my_files"))

    if "file" not in request.files:
        flash("Please select a file.", "warning")
        return redirect(url_for("files.my_files"))

    uploaded_file = request.files["file"]

    if uploaded_file.filename == "":
        flash("No file selected.", "warning")
        return redirect(url_for("files.my_files"))

    if not allowed_file(uploaded_file.filename):
        flash("This file type is not allowed.", "danger")
        return redirect(url_for("files.my_files"))

    original_name = secure_filename(uploaded_file.filename)

    if not original_name:
        flash("Invalid file name.", "danger")
        return redirect(url_for("files.my_files"))

    user_id = session["user_id"]

    # ==================================
    # VALIDATE SELECTED FOLDER
    # ==================================

    folder_id = request.form.get("folder_id", "").strip()

    if folder_id:

        try:
            selected_folder = database.folders.find_one({
                "_id": ObjectId(folder_id),
                "user_id": user_id,
                "is_deleted": False
            })

        except (InvalidId, TypeError):
            selected_folder = None

        if selected_folder is None:
            flash("Selected folder is invalid.", "danger")
            return redirect(url_for("files.my_files"))

    else:
        folder_id = None

    # ==================================
    # CREATE USER UPLOAD DIRECTORY
    # ==================================

    user_folder = os.path.join(
        current_app.config["UPLOAD_FOLDER"],
        secure_filename(user_id)
    )

    os.makedirs(user_folder, exist_ok=True)

    extension = original_name.rsplit(".", 1)[1].lower()

    stored_name = f"{uuid4().hex}.{extension}"

    file_path = os.path.join(
        user_folder,
        stored_name
    )

    try:

        uploaded_file.save(file_path)

        file_size = os.path.getsize(file_path)

        file_document = {
            "user_id": user_id,
            "original_name": original_name,
            "stored_name": stored_name,
            "file_path": file_path,
            "file_size": file_size,
            "extension": extension,
            "folder_id": folder_id,
            "uploaded_at": datetime.now(timezone.utc),
            "is_deleted": False
        }

        database.files.insert_one(file_document)

        flash("File uploaded successfully!", "success")

    except Exception:

        if os.path.exists(file_path):
            os.remove(file_path)

        flash("File upload failed. Please try again.", "danger")

    return redirect(url_for("files.my_files"))


# ==========================================
# DOWNLOAD FILE
# ==========================================

@files_bp.route("/download/<file_id>")
def download_file(file_id):

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("files.my_files"))

    try:

        file_document = database.files.find_one({
            "_id": ObjectId(file_id),
            "user_id": session["user_id"],
            "is_deleted": False
        })

    except (InvalidId, TypeError):
        file_document = None

    if not file_document:
        flash("File not found.", "danger")
        return redirect(url_for("files.my_files"))

    file_path = file_document["file_path"]

    if not os.path.isfile(file_path):
        flash("File is missing from storage.", "danger")
        return redirect(url_for("files.my_files"))

    return send_file(
        file_path,
        as_attachment=True,
        download_name=file_document["original_name"]
    )


# ==========================================
# MOVE FILE TO TRASH
# ==========================================

@files_bp.route("/delete/<file_id>", methods=["POST"])
def delete_file(file_id):

    if "user_id" not in session:
        flash("Please sign in first.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("files.my_files"))

    try:

        result = database.files.update_one(
            {
                "_id": ObjectId(file_id),
                "user_id": session["user_id"],
                "is_deleted": False
            },
            {
                "$set": {
                    "is_deleted": True,
                    "deleted_at": datetime.now(timezone.utc)
                }
            }
        )

        if result.modified_count > 0:
            flash("File moved to Trash successfully.", "success")
        else:
            flash("File not found.", "warning")

    except (InvalidId, TypeError):
        flash("Invalid file ID.", "danger")

    return redirect(url_for("files.my_files"))
