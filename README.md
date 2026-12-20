
# CloudNest – Cloud File Manager
# developed by rabia

CloudNest is a web-based cloud file management system developed using Python Flask and MongoDB.

## Features

- User Registration and Login
- Secure Password Hashing
- User Dashboard
- File Upload and Download
- File Management
- Folder Creation and Management
- Recent Files
- Trash and File Restoration
- Storage Usage Overview
- Profile and Password Settings

## Technologies Used

- Python
- Flask
- MongoDB Atlas
- HTML5
- CSS3
- JavaScript
- Bootstrap 5
- Pytest
- Git and GitHub

## Installation

1. Clone the repository.
2. Create and activate a virtual environment.
3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Create a `.env` file and configure:

   ```env
   SECRET_KEY=your-secret-key
   MONGO_URI=your-mongodb-connection-string
   DATABASE_NAME=cloudnest_db
   ```

5. Run the application:

   ```bash
   python app.py
   ```

## Testing

Run the automated tests:

```bash
pytest tests/ -v
```

## Project Status

Development and automated testing completed.
