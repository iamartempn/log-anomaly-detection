from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from log_anomaly_service.service.errors import InvalidLogsError


async def _invalid_logs_response(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(error)})


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(InvalidLogsError, _invalid_logs_response)
