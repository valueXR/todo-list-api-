from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from database import Base, engine
from routers import todos
from schemas import ErrorBody, ErrorDetail, ErrorResponse

HTTP_ERROR_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    500: "INTERNAL_SERVER_ERROR",
}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Ensure SQLite tables exist before serving requests."""
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Todo List API",
    description="RESTful Todo List API built with FastAPI, Pydantic, and SQLite (SQLAlchemy).",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)


def _build_error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
) -> JSONResponse:
    """Serialize all API errors into a single consistent JSON envelope."""
    payload = ErrorResponse(
        error=ErrorBody(
            code=code,
            message=message,
            status=status_code,
            details=details or [],
        )
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump())


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Format HTTP exceptions (404, 405, etc.) using the standard error envelope."""
    code = HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR")
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return _build_error_response(status_code=exc.status_code, code=code, message=message)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Format Pydantic/FastAPI 422 validation errors using the standard error envelope."""
    details: list[ErrorDetail] = []
    for err in exc.errors():
        loc = err.get("loc", ())
        field = ".".join(str(part) for part in loc) if loc else None
        details.append(
            ErrorDetail(
                field=field,
                message=err.get("msg", "Invalid value"),
                type=err.get("type"),
            )
        )
    return _build_error_response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="Request validation failed",
        details=details,
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    """Catch unexpected server exceptions without leaking internal details."""
    return _build_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected internal error occurred",
    )


app.include_router(todos.router)
