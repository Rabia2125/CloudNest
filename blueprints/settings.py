
import re

from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    session,
    flash,
    request
)

from bson import ObjectId
from extensions import bcrypt
from database import get_database


# ==========================================
# SETTINGS BLUEPRINT
# ==========================================

settings_bp = Blueprint(
    "settings",
    __name__,
    url_prefix="/settings"
)


# ==========================================
# PASSWORD VALIDATION
# ==========================================

def validate_password(password):

    if len(password) < 8:
        return "Password must contain at least 8 characters."

    if not re.search(r"[A-Z]", password):
        return "Password must contain an uppercase letter."

    if not re.search(r"[a-z]", password):
        return "Password must contain a lowercase letter."

    if not re.search(r"\d", password):
        return "Password must contain a number."

    if not re.search(r"[^A-Za-z0-9]", password):
        return "Password must contain a special character."

    return None


# ==========================================
# SETTINGS HOME
# ==========================================

@settings_bp.route("/", methods=["GET", "POST"])
def settings_home():

    if "user_id" not in session:
        flash("Please sign in to access Settings.", "warning")
        return redirect(url_for("auth.login"))

    database = get_database()

    if database is None:
        flash("Database connection is unavailable.", "danger")
        return redirect(url_for("dashboard.home"))

    user_id = session.get("user_id")

    try:
        user = database.users.find_one({
            "_id": ObjectId(user_id)
        })
    except Exception:
        user = None

    if user is None:
        session.clear()
        flash("Your account could not be found. Please sign in again.", "danger")
        return redirect(url_for("auth.login"))

    if request.method == "POST":

        action = request.form.get("action", "").strip()

        # ==================================
        # UPDATE PROFILE
        # ==================================

        if action == "update_profile":

            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()

            if not name or not email:
                flash("Name and email are required.", "danger")

            elif len(name) > 100:
                flash("Name cannot exceed 100 characters.", "danger")

            elif len(email) > 254 or not re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+",
                email
            ):
                flash("Please enter a valid email address.", "danger")

            else:

                existing_user = database.users.find_one({
                    "email": email,
                    "_id": {"$ne": user["_id"]}
                })

                if existing_user:
                    flash("This email address is already registered.", "danger")

                else:

                    database.users.update_one(
                        {"_id": user["_id"]},
                        {
                            "$set": {
                                "name": name,
                                "email": email
                            }
                        }
                    )

                    session["user_name"] = name
                    session["user_email"] = email

                    flash("Profile updated successfully!", "success")

            return redirect(url_for("settings.settings_home"))

        # ==================================
        # CHANGE PASSWORD
        # ==================================

        elif action == "change_password":

            current_password = request.form.get(
                "current_password",
                ""
            )

            new_password = request.form.get(
                "new_password",
                ""
            )

            confirm_password = request.form.get(
                "confirm_password",
                ""
            )

            if not current_password or not new_password or not confirm_password:
                flash("Please fill in all password fields.", "danger")

            elif not bcrypt.check_password_hash(
                user["password"],
                current_password
            ):
                flash("Your current password is incorrect.", "danger")

            else:

                password_error = validate_password(new_password)

                if password_error:
                    flash(password_error, "danger")

                elif new_password != confirm_password:
                    flash("New password and confirmation do not match.", "danger")

                elif bcrypt.check_password_hash(
                    user["password"],
                    new_password
                ):
                    flash("New password must be different from your current password.", "warning")

                else:

                    hashed_password = bcrypt.generate_password_hash(
                        new_password
                    ).decode("utf-8")

                    database.users.update_one(
                        {"_id": user["_id"]},
                        {
                            "$set": {
                                "password": hashed_password
                            }
                        }
                    )

                    flash("Password changed successfully!", "success")

            return redirect(url_for("settings.settings_home"))

        else:
            flash("Invalid settings action.", "danger")
            return redirect(url_for("settings.settings_home"))

    # ==================================
    # DISPLAY SETTINGS PAGE
    # ==================================

    return render_template(
        "settings/settings.html",
        user=user,
        user_name=session.get("user_name", "User"),
        user_email=session.get("user_email", "")
    )
