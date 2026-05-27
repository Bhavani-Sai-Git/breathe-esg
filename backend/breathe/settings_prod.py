"""
settings_prod.py — Production overrides when DATABASE_URL is set (Render).
Import this via DJANGO_SETTINGS_MODULE or at the bottom of settings.py.
"""
import os

DATABASE_URL = os.environ.get('DATABASE_URL')
if DATABASE_URL:
    import dj_database_url
    DATABASES = {
        'default': dj_database_url.config(default=DATABASE_URL, conn_max_age=600)
    }
