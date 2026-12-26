"""Uniform JSON error handling for the CineReserve API."""
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, ParseError, UnsupportedMediaType
from rest_framework.response import Response
from rest_framework.views import exception_handler


class BookingError(Exception):
    """Business-rule error raised by the service layer and rendered by the views."""

    def __init__(self, status_code: int, code: str, message: str, details=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def error_payload(code: str, message: str, details=None) -> dict:
    """All API errors share this shape: {"error": {"code", "message", "details"?}}."""
    error = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {"error": error}


def first_validation_error(errors) -> tuple[str, str]:
    """Returns (message, code) of the first DRF serializer error, however deeply nested."""
    if isinstance(errors, dict):
        for value in errors.values():
            message, code = first_validation_error(value)
            if message:
                return message, code
    elif isinstance(errors, (list, tuple)):
        for item in errors:
            message, code = first_validation_error(item)
            if message:
                return message, code
    elif errors is not None:
        return str(errors), str(getattr(errors, "code", None) or "invalid")
    return "", "invalid"


def validation_error_from_serializer(serializer) -> BookingError:
    """Turns serializer.errors into a 400 BookingError with a meaningful code/message."""
    message, code = first_validation_error(serializer.errors)
    return BookingError(
        status.HTTP_400_BAD_REQUEST,
        (code or "invalid").upper(),
        message or "Invalid request data.",
        details=serializer.errors,
    )


def api_exception_handler(exc, context):
    """Wraps business errors and DRF's built-in exceptions in our JSON envelope."""
    # Business-rule errors raised by the service / views.
    if isinstance(exc, BookingError):
        return Response(
            error_payload(exc.code, exc.message, exc.details), status=exc.status_code
        )

    # DRF built-in exceptions: 404, 405, invalid JSON, unsupported media type, ...
    response = exception_handler(exc, context)
    if response is None:
        return None

    request = context.get("request")
    method = getattr(request, "method", "")
    code = "API_ERROR"
    message = "The request could not be processed."
    details = None

    if isinstance(exc, Http404):
        code, message = "NOT_FOUND", "The requested resource was not found."
    elif isinstance(exc, ParseError):
        code, message = "INVALID_JSON", "Request body is not valid JSON."
    elif isinstance(exc, UnsupportedMediaType):
        code, message = "UNSUPPORTED_MEDIA_TYPE", "Content-Type must be application/json."
    elif isinstance(exc, APIException):
        detail = exc.detail
        if isinstance(detail, dict) and set(detail.keys()) == {"detail"}:
            detail = detail["detail"]
        if isinstance(detail, list) and len(detail) == 1 and not isinstance(detail[0], (dict, list)):
            detail = detail[0]
        if isinstance(detail, str):
            message = detail
            if response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED:
                code = "METHOD_NOT_ALLOWED"
                message = f"HTTP method {method} is not allowed on this endpoint."
            elif response.status_code == status.HTTP_404_NOT_FOUND:
                code = "NOT_FOUND"
        else:
            details = detail

    response.data = error_payload(code, message, details)
    return response
