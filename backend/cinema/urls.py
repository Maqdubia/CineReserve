from django.urls import path, re_path

from . import posters, views

app_name = "cinema"

urlpatterns = [
    path("posters/<int:movie_id>/", posters.poster, name="poster"),
    # Movies & seats
    path("movies/", views.movie_list, name="movie-list"),
    path("movies/<str:movie_id>/", views.movie_detail, name="movie-detail"),
    path("movies/<str:movie_id>/seats/", views.movie_seats, name="movie-seats"),
    # Catalogue (TMDB 5000 + demo shows)
    path("catalogue/", views.catalogue_list, name="catalogue-list"),
    path("catalogue/filters/", views.catalogue_filters, name="catalogue-filters"),
    path("catalogue/<str:movie_id>/", views.catalogue_detail, name="catalogue-detail"),
    path("catalogue/<str:movie_id>/credits/", views.catalogue_credits, name="catalogue-credits"),
    # Users
    path("users/", views.user_list_create, name="user-list-create"),
    path("users/<str:user_id>/", views.user_detail, name="user-detail"),
    path("users/<str:user_id>/bookings/", views.user_bookings, name="user-bookings"),
    # Bookings
    path("bookings/", views.booking_create, name="booking-create"),
    path("bookings/<str:booking_id>/", views.booking_detail, name="booking-detail"),
    path("bookings/<str:booking_id>/cancel/", views.booking_cancel, name="booking-cancel"),
    # Anything else under /api/ -> JSON 404
    re_path(r"^.*$", views.api_not_found, name="api-not-found"),
]
