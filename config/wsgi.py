"""Punto de entrada WSGI de ReservaFit (gunicorn, Render o Vercel)."""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()


def _prepare_ephemeral_db():
    """En Vercel sin DATABASE_URL, crea la base SQLite en /tmp con datos de ejemplo."""
    from django.conf import settings

    if not getattr(settings, "USES_EPHEMERAL_DB", False) or settings.SQLITE_PATH.exists():
        return
    from django.core.management import call_command

    call_command("migrate", interactive=False, verbosity=0)
    call_command("seed_demo", verbosity=0)


_prepare_ephemeral_db()

# Vercel busca una variable llamada "app".
app = application
