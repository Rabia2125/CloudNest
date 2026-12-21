
from io import BytesIO
from datetime import datetime, timezone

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
from gridfs import GridFSBucket
from gridfs.errors import NoFile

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
# GRIDFS STORAGE
# ==========================================

def get_gridfs_bucket(database):
    return GridFSBucket(
        database,
        bucket_name="cloudnest_files"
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
# UPLOAD FILE TO MONGODB GRIDFS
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

    # Validate selected folder.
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

    extension = original_name.rsplit(".", 1)[1].lower()

    gridfs_bucket = get_gridfs_bucket(database)
    gridfs_id = None

    try:

        # Store actual file content in MongoDB GridFS.
        gridfs_id = gridfs_bucket.upload_from_stream(
            original_name,
            uploaded_file.stream,
            metadata={
                "user_id": user_id,
                "original_name": original_name,
                "extension": extension
            }
        )

        # Get actual stored file size.
        gridfs_document = database["cloudnest_files.files"].find_one({
            "_id": gridfs_id
        })

        if gridfs_document is None:
            raise RuntimeError("Uploaded file could not be verified.")

        file_size = gridfs_document["length"]

        # Store file information in the existing files collection.
        file_document = {
            "user_id": user_id,
            "original_name": original_name,
            "stored_name": original_name,
            "gridfs_id": gridfs_id,
            "file_size": file_size,
            "extension": extension,
            "folder_id": folder_id,
            "uploaded_at": datetime.now(timezone.utc),
            "is_deleted": False,
            "content_type": uploaded_file.mimetype
        }

        database.files.insert_one(file_document)

        flash("File uploaded successfully to MongoDB!", "success")

    except Exception as error:

        # Remove GridFS data if metadata saving fails.
        if gridfs_id is not None:
            try:
                gridfs_bucket.delete(gridfs_id)
            except Exception:
                pass

        current_app.logger.exception("GridFS upload failed: %s", error)

        flash(
            "File upload failed. Please try again.",
            "danger"
        )

    return redirect(url_for("files.my_files"))


# ==========================================
# DOWNLOAD FILE FROM MONGODB GRIDFS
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

    gridfs_id = file_document.get("gridfs_id")

    if not gridfs_id:
        flash(
            "This file is not available in MongoDB storage. Please upload it again.",
            "warning"
        )
        return redirect(url_for("files.my_files"))

    try:

        gridfs_bucket = get_gridfs_bucket(database)

        download_stream = gridfs_bucket.open_download_stream(
            gridfs_id
        )

        file_data = download_stream.read()

        return send_file(
            BytesIO(file_data),
            as_attachment=True,
            download_name=file_document["original_name"],
            mimetype=file_document.get(
                "content_type",
                "application/octet-stream"
            )
        )

    except (NoFile, Exception) as error:

        current_app.logger.exception(
            "GridFS download failed: %s",
            error
        )

        flash("File could not be downloaded.", "danger")
        return redirect(url_for("files.my_files"))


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
