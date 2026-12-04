# SOET Campus Events (Flask + SQLite)

## Run
    pip install flask
    python app.py
Open http://localhost:5000

The database file (events.db) is created automatically with the tables
Students, Events, Registrations, Feedback, Notifications and sample SOET students.
To reset everything, stop the app and delete events.db.

## Logins
Admin (school): admin@school.edu / admin123  (only the admin can create events)
Students: firstname.lastname@student.mvn.edu / student123, e.g. mutende.mulenga@student.mvn.edu
New students can sign up on the login page.

## Host on PythonAnywhere (free link)
1. Upload this folder, open a Bash console, run: pip install --user flask
2. Web tab -> Add new web app -> Manual configuration (Python 3.x)
3. In the WSGI file add:  import sys; sys.path.insert(0, "/home/YOURNAME/college-events"); from app import app as application
4. Click Reload.
