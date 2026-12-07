from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.exceptions import SmartFuelError
from app.db.migrate import run_migrations
from app.db.seed import seed_database
from app.db.session import Base, SessionLocal, engine
from app.models import *  # noqa: F401, F403 - ensure all 16 tables are registered with Base
from app.routers import admin, ai, auth, customer, delivery, manager, notifications, orders, stations, v1_compat


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    run_migrations(engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Intelligent Fuel Availability and Demand Prediction Platform (SmartFuel SRS)",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(SmartFuelError)
    async def smartfuel_error_handler(_request: Request, exc: SmartFuelError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_code": exc.error_code},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Input validation failed.",
                "error_code": "VALIDATION_ERROR",
                "errors": exc.errors(),
            },
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(_request: Request, _exc: IntegrityError):
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Database constraint violation or duplicate record.",
                "error_code": "CONFLICT",
            },
        )

    @app.get("/health", tags=["Health"])
    def health_check():
        return {"status": "ok", "service": settings.APP_NAME, "version": settings.APP_VERSION}

    app.include_router(auth.router)
    app.include_router(stations.router)
    app.include_router(manager.router)
    app.include_router(customer.router)
    app.include_router(orders.router)
    app.include_router(delivery.router)
    app.include_router(admin.router)
    app.include_router(notifications.router)
    app.include_router(ai.router)
    app.include_router(v1_compat.router)

    return app


app = create_app()
