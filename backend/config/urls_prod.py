from django.conf import settings
from django.http import FileResponse
from django.urls import re_path
from .urls import urlpatterns as base

def website(request):
    return FileResponse(open(settings.WHITENOISE_ROOT / "index.html", "rb"), content_type="text/html")

urlpatterns = base + [re_path(r"^(?!api/|admin/).*$", website)]
