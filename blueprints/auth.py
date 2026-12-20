
import re
from datetime import datetime, timezone

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session
)

from database import get_database
from extensions import bcrypt


# ==========================================
# AUTHENTICATION BLUEPRINT
# ==========================================

auth_bp = Blueprint(
    "auth",
    __name__,
    url_prefix="/auth"
)


# ==========================================
# PASSWORD VALIDATION
# ==========================================

def validate_password(password):

    if len(password) < 8:
        return "Password must contain at least 8 characters."

    if not re.search(r"[A-Z]", password):
        return "Password must contain at least one uppercase letter."

    if not re.search(r"[a-z]", password):
        return "Password must contain at least one lowercase letter."

    if not re.search(r"[0-9]", password):
        return "Password must contain at least one number."

    if not re.search(r"[^A-Za-z0-9]", password):
        return "Password must contain at least one special character."

    return None


# ==========================================
# SIGNUP ROUTE
# ==========================================

@auth_bp.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password or not confirm_password:
            flash("All fields are required.", "danger")
            return redirect(url_for("auth.signup"))

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("auth.signup"))

        password_error = validate_password(password)

        if password_error:
            flash(password_error, "danger")
            return redirect(url_for("auth.signup"))

        database = get_database()

        if database is None:
            flash("Database connection is unavailable.", "danger")
            return redirect(url_for("auth.signup"))

        existing_user = database.users.find_one({
            "email": email
        })

        if existing_user:
            flash("An account with this email already exists.", "warning")
            return redirect(url_for("auth.signup"))

        hashed_password = bcrypt.generate_password_hash(
            password
        ).decode("utf-8")

        user = {
            "name": name,
            "email": email,
            "password": hashed_password,
            "created_at": datetime.now(timezone.utc)
        }

        database.users.insert_one(user)

        flash(
            "Account created successfully. Please log in.",
            "success"
        )

        return redirect(url_for("auth.login"))

    return render_template("auth/signup.html")


# ==========================================
# LOGIN ROUTE
# ==========================================

@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Email and password are required.", "danger")
            return redirect(url_for("auth.login"))

        database = get_database()

        if database is None:
            flash("Database connection is unavailable.", "danger")
            return redirect(url_for("auth.login"))

        user = database.users.find_one({
            "email": email
        })

        if user and bcrypt.check_password_hash(
            user["password"],
            password
        ):

            session.clear()

            session["user_id"] = str(user["_id"])
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]

            flash("Login successful!", "success")

            return redirect(url_for("dashboard.home"))

        flash("Invalid email or password.", "danger")

        return redirect(url_for("auth.login"))

    return render_template("auth/login.html")


# ==========================================
# FORGOT PASSWORD ROUTE
# ==========================================

@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not email or not new_password or not confirm_password:
            flash("All fields are required.", "danger")
            return redirect(url_for("auth.forgot_password"))

        if new_password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("auth.forgot_password"))

        password_error = validate_password(new_password)

        if password_error:
            flash(password_error, "danger")
            return redirect(url_for("auth.forgot_password"))

        database = get_database()

        if database is None:
            flash("Database connection is unavailable.", "danger")
            return redirect(url_for("auth.forgot_password"))

        user = database.users.find_one({
            "email": email
        })

        if user is None:
            flash(
                "No account found with this email address.",
                "danger"
            )
            return redirect(url_for("auth.forgot_password"))

        hashed_password = bcrypt.generate_password_hash(
            new_password
        ).decode("utf-8")

        database.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "password": hashed_password,
                    "password_updated_at": datetime.now(timezone.utc)
                }
            }
        )

        flash(
            "Password updated successfully. Please sign in.",
            "success"
        )

        return redirect(url_for("auth.login"))

    return render_template("auth/forgot_password.html")


# ==========================================
# LOGOUT ROUTE
# ==========================================

@auth_bp.route("/logout")
def logout():

    session.clear()

    flash(
        "You have been logged out successfully.",
        "success"
    )

    return redirect(url_for("auth.login"))
