from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

class ApiError(Exception):
    def __init__(self, status_code, code, message):
        self.status_code = status_code
        self.code = code
        self.message = message

def envelope(data=None, error=None):
    return {"data": data, "error": error}

def error_response(status_code, code, message, details=None):
    err = {"code": code, "message": message}
    if details is not None:
        err["details"] = details
    return JSONResponse(status_code=status_code, content=envelope(error=err))

async def api_error_handler(request: Request, exc: ApiError):
    return error_response(exc.status_code, exc.code, exc.message)

async def validation_handler(request: Request, exc: RequestValidationError):
    details = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]} for e in exc.errors()]
    return error_response(422, "validation_error", "Please check the highlighted fields.", details)

async def unhandled_handler(request: Request, exc: Exception):
    return error_response(500, "internal_error", "Something went wrong. Please try again.")
