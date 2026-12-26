"""Redirects to a movie's TMDB poster. The API token stays on the server."""
import json
import os
from urllib.request import Request, urlopen

from django.http import HttpResponseNotFound, HttpResponseRedirect

from .models import Movie

# tmdb_id -> poster path, remembered until the server restarts.
_cache: dict[int, str] = {}


def poster(request, movie_id: int):
    token = os.environ.get("TMDB_API_READ_ACCESS_TOKEN", "").strip()
    tmdb_id = Movie.objects.filter(pk=movie_id).values_list("tmdb_id", flat=True).first()
    if not token or not tmdb_id:
        return HttpResponseNotFound()

    if tmdb_id not in _cache:
        api_request = Request(
            f"https://api.themoviedb.org/3/movie/{tmdb_id}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        try:
            with urlopen(api_request, timeout=8) as response:
                _cache[tmdb_id] = json.load(response).get("poster_path") or ""
        except (OSError, ValueError) as error:
            print(f"Poster lookup failed for TMDB id {tmdb_id}: {error}")
            return HttpResponseNotFound()

    if not _cache[tmdb_id]:
        return HttpResponseNotFound()
    return HttpResponseRedirect(f"https://image.tmdb.org/t/p/w500{_cache[tmdb_id]}")