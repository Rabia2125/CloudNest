
import os

from flask import Flask, redirect, url_for, render_template

from config import Config
from database import connect_database, get_database, close_database
from extensions import bcrypt, mail

# ==================================
# IMPORT BLUEPRINTS
# ==================================

from blueprints.auth import auth_bp
from blueprints.dashboard import dashboard_bp
from blueprints.files import files_bp
from blueprints.folders import folders_bp
from blueprints.recent import recent_bp
from blueprints.trash import trash_bp
from blueprints.storage import storage_bp
from blueprints.settings import settings_bp


# ==================================
# CREATE FLASK APPLICATION
# ==================================

app = Flask(__name__)

app.config.from_object(Config)


# ==================================
# INITIALIZE EXTENSIONS
# ==================================

bcrypt.init_app(app)
mail.init_app(app)


# ==================================
# REGISTER BLUEPRINTS
# ==================================

app.register_blueprint(auth_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(files_bp)
app.register_blueprint(folders_bp)
app.register_blueprint(recent_bp)
app.register_blueprint(trash_bp)
app.register_blueprint(storage_bp)
app.register_blueprint(settings_bp)


# ==================================
# CREATE UPLOAD DIRECTORY
# ==================================

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)


# ==================================
# HOME ROUTE
# ==================================

@app.route("/")
def home():
    return render_template("landing.html")


# ==================================
# DATABASE TEST ROUTE
# ==================================

@app.route("/db-test")
def database_test():

    database = get_database()

    if database is None:
        return {
            "status": "error",
            "message": "MongoDB is not connected!"
        }, 500

    return {
        "status": "success",
        "message": "CloudNest Database Connected!",
        "database": database.name,
        "collections": database.list_collection_names()
    }


# ==================================
# APPLICATION START
# ==================================

if __name__ == "__main__":

    database = connect_database()

    if database is not None:

        try:
            app.run(
                debug=app.config["DEBUG"],
                use_reloader=False
            )

        finally:
            close_database()

    else:
        print("CloudNest could not start because MongoDB is unavailable.")
