
import models
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
from typing import Annotated
from fastapi import FastAPI, status , HTTPException , Request, Depends, BackgroundTasks
from fastapi.responses import RedirectResponse
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from database import Base, engine, get_db, AsyncSessionLocal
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
RATE_LIMIT_READ_URL_REQUESTS = os.getenv("RATE_LIMIT_READ_URL_REQUESTS")

@app.get("/")
async def home():
    return {
        "Message" : "Ok" 
    }

@app.get("/{shortcode}", status_code=status.HTTP_302_FOUND)
async def get_shortcode(shortcode : str, request : Request, background_tasks : BackgroundTasks ,  db : Annotated[AsyncSession, Depends(get_db)]):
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
    if c == RATE_LIMIT_READ_URL_REQUESTS:
        diff = (rows[0] + timedelta(seconds=60)) - now
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail= f"Too many requests, try again after {diff.total_seconds()} seconds"
        )

    result = await db.execute(
        select(models.Links).
        where(or_(    
            models.Links.shortcode == shortcode,
            models.Links.custom_alias == shortcode),
            models.Links.expiration_date > now)  # Added runtime expiration check 
    )
    data = result.scalars().first()
    long_url = data.long_url

    if not long_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid shortcode"
        )
    if data.status != "Active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Link is not Active"
        )
    now = datetime.now()
    background_tasks.add_task(click , request , now, shortcode)
    return RedirectResponse(url= long_url, status_code = status.HTTP_302_FOUND)


async def click(request : Request, now , shortcode):
    async with AsyncSessionLocal() as db:
        result = await db.execute(
                select(models.Links).where(or_(
                    models.Links.shortcode == (shortcode),
                    models.Links.custom_alias == shortcode
            )))
        data = result.scalars().first()
        user_id = data.user_id
        link_id = data.link_id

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
