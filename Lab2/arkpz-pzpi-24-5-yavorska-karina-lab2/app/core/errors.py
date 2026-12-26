"""Application exceptions and their conversion into localized JSON responses."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError

from app.core.i18n import translate

logger = logging.getLogger(__name__)

# MongoDB server error code for a failed $jsonSchema validation.
DOCUMENT_VALIDATION_FAILURE = 121


class AppError(Exception):
    """Base error with an HTTP status, a stable message code and parameters."""

    status_code: int = status.HTTP_400_BAD_REQUEST

    def __init__(self, code: str, status_code: int | None = None, **params: object) -> None:
        super().__init__(code)
        self.code = code
        self.params = params
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(AppError):
    """The requested document does not exist."""

    status_code = status.HTTP_404_NOT_FOUND

    def __init__(self, entity: str) -> None:
        super().__init__("not_found", entity=entity)


class ConflictError(AppError):
    """The request conflicts with the current state of data."""

    status_code = status.HTTP_409_CONFLICT


class AuthError(AppError):
    """Credentials are missing or invalid."""

    status_code = status.HTTP_401_UNAUTHORIZED


class ForbiddenError(AppError):
    """The caller is authenticated but lacks permissions."""

    status_code = status.HTTP_403_FORBIDDEN

    def __init__(self, code: str = "forbidden", **params: object) -> None:
        super().__init__(code, **params)


class BusinessRuleError(AppError):
    """Input is well-formed but violates a domain rule."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT


def _locale_of(request: Request) -> str:
    return getattr(request.state, "locale", "uk")


def _error_response(
    request: Request, status_code: int, code: str, details: object = None, **params: object
) -> JSONResponse:
    body: dict = {
        "error": {"code": code, "message": translate(code, _locale_of(request), **params)}
    }
    if details is not None:
        body["error"]["details"] = jsonable_encoder(details)
    return JSONResponse(status_code=status_code, content=body)


def _duplicate_field(exc: DuplicateKeyError) -> str:
    """Name of the unique field that caused a duplicate key error."""
    key_value = (exc.details or {}).get("keyValue") or {}
    return ", ".join(key_value) or "?"


def register_error_handlers(app: FastAPI) -> None:
    """Attach handlers that turn exceptions into ``{"error": {...}}`` bodies."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return _error_response(request, exc.status_code, exc.code, **exc.params)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error_response(
            request, status.HTTP_422_UNPROCESSABLE_CONTENT, "validation_error", details=exc.errors()
        )

    @app.exception_handler(DuplicateKeyError)
    async def handle_duplicate(request: Request, exc: DuplicateKeyError) -> JSONResponse:
        return _error_response(
            request, status.HTTP_409_CONFLICT, "duplicate", field=_duplicate_field(exc)
        )

    @app.exception_handler(OperationFailure)
    async def handle_operation(request: Request, exc: OperationFailure) -> JSONResponse:
        if exc.code == DOCUMENT_VALIDATION_FAILURE:
            return _error_response(
                request, status.HTTP_422_UNPROCESSABLE_CONTENT, "schema_violation"
            )
        logger.exception("MongoDB operation failed")
        return _error_response(request, status.HTTP_500_INTERNAL_SERVER_ERROR, "database_error")

    @app.exception_handler(PyMongoError)
    async def handle_database(request: Request, exc: PyMongoError) -> JSONResponse:
        logger.exception("MongoDB is unavailable or returned an error")
        return _error_response(request, status.HTTP_503_SERVICE_UNAVAILABLE, "database_error")
