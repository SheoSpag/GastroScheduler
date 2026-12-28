from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.routes.idex_router import router
from app.exceptions.customError import CustomError 
from sqlalchemy.exc import DataError

app = FastAPI()

app.include_router(router)


@app.exception_handler(CustomError)
async def custom_error_handler(request: Request, exc: CustomError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail}
    )

@app.exception_handler(DataError)
@app.exception_handler(OverflowError)
async def out_of_range_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=422, content={"error": "A value is out of range"})
