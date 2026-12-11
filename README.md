# ARIT Fashion Katsina Training Center Website

A starter management website built with Python (Flask), HTML, CSS, JavaScript and SQLite.
It includes an admin login, dashboard, student records, attendance, payment records and basic reports.

## Run on Windows

1. Install Python 3.10 or newer.
2. Extract this ZIP file.
3. Open Command Prompt inside the extracted `arit_fashion_website` folder.
4. Create and activate a virtual environment:

   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```

5. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

6. Start the website:

   ```bash
   python app.py
   ```

7. Open `http://127.0.0.1:5000` in your browser.

## First login

- Username: `admin`
- Password: `Arit@12345`

Before deploying online, set a strong secret key and optionally enable secure cookies:

```bash
set ARIT_SECRET_KEY=replace-with-a-long-random-secret
set ARIT_HTTPS=true
```

Change the default admin password from **Settings** after the first login.
This starter uses SQLite so it can run locally without a database server. MySQL can be
configured for a production deployment.

## Included modules

- Dashboard summary
- Student registration, listing, search and editing
- Daily attendance
- Payment recording and history
- Basic reports
- Centre branding images

## Important before real-world use

This is a starter version, not yet a hardened production system. Before using it for
real student or financial records, add role-based staff accounts, password-change
functionality, CSRF protection, database backups, audit logs, input validation,
HTTPS, secure production configuration and tested MySQL deployment.
