# Good Ground Cafe Management

A Django-based cafe operations app with staff sign-in, a point of sale, order tracking, menu and inventory management, and downloadable sales reports.

## Run locally

Python 3.12 or newer is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python cafe/manage.py migrate
python cafe/manage.py createsuperuser
python cafe/manage.py runserver
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) and sign in with the staff account you created.

## Set up your cafe

1. Add menu categories in **Menu**.
2. Add ingredients in **Inventory** and set their on-hand quantity and reorder level.
3. Add menu items, optionally linking each item to an ingredient and the amount used per serving. Linked stock is deducted when an order is placed and returned if an order is cancelled.
4. Take orders from **New order** and move them through preparation in **Orders**.
5. View completed sales for a date range and export order details from **Reports**.

The Django admin is available at `/admin/` for user and data administration.

## Configuration

The local development settings use SQLite, `Asia/Kolkata`, and `DEBUG=True`. For a deployment, set `DJANGO_DEBUG=0`, provide a strong `DJANGO_SECRET_KEY`, and set `DJANGO_ALLOWED_HOSTS` to a comma-separated list of the hostnames serving the app. Use a production WSGI/ASGI server and configure HTTPS, secure cookies, static files, database backups, and staff access controls appropriate for your deployment.

Run the app tests with:

```bash
python cafe/manage.py test cafe_mgmt
```
