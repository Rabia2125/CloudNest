
import os
from dotenv import load_dotenv

load_dotenv()


class Config:

    # Application Security
    SECRET_KEY = os.getenv(
        "SECRET_KEY",
        "cloudnest-development-secret-key"
    )

    # MongoDB Configuration
    MONGO_URI = os.getenv("MONGO_URI")

    DATABASE_NAME = os.getenv(
        "DATABASE_NAME",
        "cloudnest_db"
    )

    # File Upload Configuration
    UPLOAD_FOLDER = os.path.join(
        os.getcwd(),
        "uploads"
    )

    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50 MB

    # Allowed File Extensions
    ALLOWED_EXTENSIONS = {
        "pdf",
        "doc",
        "docx",
        "txt",
        "png",
        "jpg",
        "jpeg",
        "gif",
        "webp",
        "xlsx",
        "xls",
        "ppt",
        "pptx",
        "zip"
    }

    # Flask Configuration
    DEBUG = True
