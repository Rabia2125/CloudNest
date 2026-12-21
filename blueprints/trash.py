
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from gridfs import GridFSBucket
from gridfs.errors import NoFile

from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    session,
    flash,
    current_app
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
# GRIDFS STORAGE
# ==========================================

def get_gridfs_bucket(database):
    return GridFSBucket(
        database,
        bucket_name="cloudnest_files"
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

    file_document = database.files.find_one({
        "_id": object_id,
        "user_id": session.get("user_id"),
        "is_deleted": True
    })

    if file_document is None:
        flash("File not found in Trash.", "warning")
        return redirect(url_for("trash.trash_home"))

    try:

        gridfs_id = file_document.get("gridfs_id")

        # Delete actual file content from GridFS.
        if gridfs_id is not None:

            gridfs_bucket = get_gridfs_bucket(database)

            gridfs_bucket.delete(gridfs_id)

        # Remove file metadata from MongoDB.
        database.files.delete_one({
            "_id": object_id,
            "user_id": session.get("user_id"),
            "is_deleted": True
        })

        flash("File permanently deleted!", "success")

    except NoFile:

        current_app.logger.exception(
            "GridFS file was not found during permanent deletion."
        )

        flash(
            "Stored file was not found. Metadata was preserved.",
            "danger"
        )

    except Exception:

        current_app.logger.exception(
            "Permanent file deletion failed."
        )

        flash(
            "Could not permanently delete the file.",
            "danger"
        )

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

    gridfs_bucket = get_gridfs_bucket(database)

    deleted_count = 0
    failed_count = 0

    for file_document in deleted_files:

        try:

            gridfs_id = file_document.get("gridfs_id")

            # Delete actual content from GridFS.
            if gridfs_id is not None:
                gridfs_bucket.delete(gridfs_id)

            # Delete metadata after GridFS deletion.
            result = database.files.delete_one({
                "_id": file_document["_id"],
                "user_id": user_id,
                "is_deleted": True
            })

            if result.deleted_count:
                deleted_count += 1

        except NoFile:

            current_app.logger.warning(
                "GridFS data missing for file %s",
                file_document.get("_id")
            )

            # Remove orphaned metadata if GridFS data is already absent.
            result = database.files.delete_one({
                "_id": file_document["_id"],
                "user_id": user_id,
                "is_deleted": True
            })

            if result.deleted_count:
                deleted_count += 1

        except Exception:

            current_app.logger.exception(
                "Failed to delete file %s from Trash.",
                file_document.get("_id")
            )

            failed_count += 1

    if failed_count:
        flash(
            f"{deleted_count} files deleted. "
            f"{failed_count} files could not be deleted.",
            "warning"
        )
    else:
        flash("Trash emptied successfully!", "success")

    return redirect(url_for("trash.trash_home"))
