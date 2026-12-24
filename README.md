# Makazi Care

Your designed pages (plain HTML + Bootstrap + CSS) wired to a Django + MySQL API by one shared `frontend/app.js`.
Your HTML and `style.css` are unchanged.

## 1. Database

Create an empty MySQL database named `makazi` using `utf8mb4`.

## 2. Backend

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
copy ..\.env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Set `DB_PASSWORD` and the other required values in `backend/.env`.

If you ran an earlier version: drop and recreate the `makazi` database and delete `backend/core/migrations/` first
(the user model changed from username to email login).

## 3. Frontend

```powershell
cd frontend
python -m http.server 5500
```

Open [http://localhost:5500/landingpage.html](http://localhost:5500/landingpage.html), keeping the backend running on port 8000.

## 4. Try it

1. Register a landlord (landlord-register.html) -> Apartments -> add a property with house types (units are created automatically).
2. Payment setup (collections.html): save your PayBill + bank details, then "Create charges" for the month.
3. Tenants -> Invite tenant, Property managers -> Onboard manager. In development the invitation email prints in the
   Django terminal and the link is also shown on screen. The invitee opens it (tenant-accept / manager-accept).
4. Tenant: view home, request maintenance / extension / relocation. Landlord/manager: approve, schedule, view reports.

## Daraja PayBill (C2B)

Tenants pay your PayBill using their Account Reference (shown on their home page). Safaricom calls the Confirmation URL
from collections.html; the payment is applied to the tenant's oldest unpaid charge. Daraja needs a public HTTPS URL:
run `ngrok http 8000`, set `PUBLIC_API_ORIGIN=https://<id>.ngrok-free.app` in `backend/.env`, restart Django, then
re-save payment settings and register the shown URLs in the Daraja portal.

## Email

Set `EMAIL_BACKEND` and SMTP settings in `backend/.env` for real invitation and reset emails. The default is the
console email backend, which prints messages in the Django terminal.

For landlord subscription renewals and rent STK Push payments, set `PUBLIC_API_ORIGIN` to the HTTPS origin of your active public tunnel in `backend/.env` (for example, `https://<id>.ngrok-free.app`), then restart Django. The `MPESA_CALLBACK_URL` value alone does not set this origin.
