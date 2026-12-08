
import models
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
from typing import Annotated
from fastapi import FastAPI, status , HTTPException , Request, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from database import Base, engine, get_db
from contextlib import asynccontextmanager
from routers import urls, users
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from services.jobs import update_expired_links

load_dotenv()
scheduler = AsyncIOScheduler()
scheduler.add_job(update_expired_links, 'interval', minutes = 5) # Schduler runs every 5 minutes

@asynccontextmanager
async def lifespan(_app : FastAPI):
    # Startup
    scheduler.start()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Shutdown
    scheduler.shutdown()
    await engine.dispose()

app = FastAPI(lifespan = lifespan)

app.include_router(users.router, prefix = "/api/users", tags=["users"])
app.include_router(urls.router, prefix = "/api/urls", tags=["urls"])

URL = os.getenv("URL")

@app.get("/")
async def home():
    return {
        "Message" : "Ok" 
    }

@app.get("/{shortcode}", status_code=status.HTTP_302_FOUND)
async def get_shortcode(shortcode : str, request : Request, db : Annotated[AsyncSession, Depends(get_db)]):
    ip = request.client.host if request.client else None
    now = datetime.now()
    result = await db.execute(
        select(models.Clicks.timestamp)
        .where(models.Clicks.ip == ip)
        .filter(models.Clicks.timestamp >= now - timedelta(seconds=60))
        .order_by(models.Clicks.timestamp).limit(100)
    )
    rows = result.scalars().all()
    c = len(rows)
    if c == 100:
        diff = (rows[0] + timedelta(seconds=60)) - now
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail= f"Too many requests, try again after {diff.total_seconds()} seconds"
        )

    result = await db.execute(
        select(models.Links.long_url).
        where(or_(    
            models.Links.shortcode == (URL + shortcode),
            models.Links.custom_alias == shortcode),
            models.Links.expiration_date > now)  # Added runtime expiration check 
    )
    long_url = result.scalars().first()

    if not long_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid shortcode"
        )

    result = await db.execute(
        select(models.Links.status).where(
            or_(
            models.Links.shortcode == (URL + shortcode),
            models.Links.custom_alias == shortcode
            )
        )
    )

    link_status = result.scalars().first()
    if link_status != "Active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Link is not Active"
        )
    
    now = datetime.now()
    await click(request , now, shortcode , db)
    return RedirectResponse(url= long_url, status_code = status.HTTP_302_FOUND)


async def click(request : Request, now , shortcode , db : Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(
            select(models.Links.user_id).where(or_(
                models.Links.shortcode == (URL + shortcode),
                models.Links.custom_alias == shortcode
        )))
    user_id = result.scalars().first()

    result = await db.execute(
        select(models.Links.link_id).where(or_(
            models.Links.shortcode == (URL + shortcode),
            models.Links.custom_alias == shortcode
    )))
    link_id = result.scalars().first()

    data = models.Clicks(
        link_id = link_id,
        user_id = user_id,
        timestamp = now,
        ip = request.client.host if request.client else None,
        user_agent = request.headers.get("user-agent")
    )

    db.add(data)
    await db.commit()
    await db.refresh(data)


@app.exception_handler(StarletteHTTPException)
async def general_http_exception_handler(request : Request, exception : StarletteHTTPException):
    return await http_exception_handler(request, exception)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request : Request, exception : RequestValidationError):
    return await request_validation_exception_handler(request, exception)
