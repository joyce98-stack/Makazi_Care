import os
from django.core.wsgi import get_wsgi_application
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "makazi.settings")
if os.getenv("DB_ENGINE", "django.db.backends.mysql") not in {"sqlite", "django.db.backends.sqlite3"}:
    import pymysql
    pymysql.install_as_MySQLdb()
application = get_wsgi_application()
