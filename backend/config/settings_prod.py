from django.core.management.utils import get_random_secret_key
from .settings import *

DEBUG = False
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or get_random_secret_key()
ALLOWED_HOSTS = [".up.railway.app"]
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
WHITENOISE_ROOT = BASE_DIR / "web"
ROOT_URLCONF = "config.urls_prod"
