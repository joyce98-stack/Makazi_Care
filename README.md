# Makazi Care

Makazi Care is a Django REST API with a separate Bootstrap/HTML frontend. `frontend/app.js` contains the shared frontend API integration.

## Requirements

- Windows PowerShell
- Python 3.12 or newer
- A modern web browser
- MySQL 8.0 or MariaDB only when you choose MySQL instead of the default SQLite database

## Quick start (PowerShell)

The workspace already includes a virtual environment at `.venv`.

### 1. Start the backend

From the workspace root:

```powershell
cd backend
& ..\.venv\Scripts\python.exe manage.py migrate
& ..\.venv\Scripts\python.exe manage.py createsuperuser
& ..\.venv\Scripts\python.exe manage.py runserver
```

The API and Django admin run at:

- API root: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- Django admin: [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/)
- Frontend URL: [http://localhost:5500/landingpage.html](http://localhost:5500/landingpage.html)

Keep the backend terminal open.

### 2. Start the frontend

Open a second terminal in the workspace root:

```powershell
cd frontend
& ..\.venv\Scripts\python.exe -m http.server 5500
```

Open [http://localhost:5500/landingpage.html](http://localhost:5500/landingpage.html).

## Using the existing virtual environment

Activation is optional. You can call the environment's Python directly, as in the commands above.

To activate it instead:

```powershell
& .\.venv\Scripts\Activate.ps1
cd backend
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

If PowerShell blocks activation, permit it only for the current terminal:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

## Database configuration

### SQLite (default)

No database setup is required unless you want to reset or replace the local database. Django uses `backend/db.sqlite3` because `DB_ENGINE` is not set to `mysql`.

To use a clean SQLite database:

```powershell
cd backend
Remove-Item db.sqlite3 -ErrorAction SilentlyContinue
& ..\.venv\Scripts\python.exe manage.py migrate
& ..\.venv\Scripts\python.exe manage.py createsuperuser
```

Do not run this command if you need to preserve existing local data.

### MySQL (optional)

Create an empty MySQL database using `utf8mb4`, then copy the example environment file:

```powershell
cd backend
Copy-Item ..\.env.example .env
```

Edit `backend/.env` and enable MySQL:

```dotenv
DB_ENGINE=mysql
DB_NAME=makazi
DB_USER=root
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=3306
```

Then apply migrations:

```powershell
& ..\.venv\Scripts\python.exe manage.py migrate
& ..\.venv\Scripts\python.exe manage.py createsuperuser
& ..\.venv\Scripts\python.exe manage.py runserver
```

MySQL credentials are loaded from `backend/.env`.

## Django administration

Create an administrator account:

```powershell
cd backend
& ..\.venv\Scripts\python.exe manage.py createsuperuser
```

Enter the administrator email and password when prompted, then start Django and open [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/).

The custom user model logs in with an email address rather than a username.

## Typical workflow

1. Start Django on port `8000`.
2. Start the static frontend server on port `5500`.
3. Register a landlord at [http://localhost:5500/landlord-register.html](http://localhost:5500/landlord-register.html).
4. Add properties and house types under Apartments.
5. Configure PayBill and bank details under Collections.
6. Generate monthly charges.
7. Invite tenants and property managers.
8. Approve tenant requests from the landlord or manager pages.

## Daraja PayBill and public callbacks

Daraja C2B callbacks require a public HTTPS URL. For local testing:

```powershell
ngrok http 8000
```

Set the generated HTTPS origin in `backend/.env`:

```dotenv
PUBLIC_API_ORIGIN=https://your-ngrok-subdomain.ngrok-free.app
```

Restart Django, then re-save payment settings and register the displayed validation and confirmation URLs in the Daraja portal.

## Email configuration

By default, Django prints invitation and password-reset email content in the backend terminal.

To send email through SMTP, set credentials in `backend/.env`:

```dotenv
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=your-email@example.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=Makazi Care <your-email@example.com>
FRONTEND_URL=http://localhost:5500
```

The application uses SMTP automatically when `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` are both configured; otherwise it uses the console email backend.

## Useful commands

Run these from `backend`:

```powershell
& ..\.venv\Scripts\python.exe manage.py makemigrations
& ..\.venv\Scripts\python.exe manage.py migrate
& ..\.venv\Scripts\python.exe manage.py createsuperuser
& ..\.venv\Scripts\python.exe manage.py check
& ..\.venv\Scripts\python.exe manage.py runserver
```

Stop either server with `Ctrl+C` in its terminal.
