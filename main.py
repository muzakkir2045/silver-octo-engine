
import models
from datetime import datetime, UTC
from typing import Annotated
from utils import generate_short_id
from fastapi import FastAPI, status , HTTPException , Request, Depends
from fastapi.responses import RedirectResponse
from schemas import UrlCreate, UrlResponse, UrlUpdate
from sqlalchemy import select, or_, func, distinct
from sqlalchemy.orm import Session
from database import Base, engine, get_db

from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException


# def lifespan(_app : FastAPI):

Base.metadata.create_all(bind=engine)

app = FastAPI()
URL = "http://127.0.0.1:8000/"

def generate_short_url(long_url, db : Annotated[Session, Depends(get_db)]):
    short_id = generate_short_id(long_url)
    result = db.execute(
        select(models.Links).where(models.Links.shortcode == short_id)
    )
    shortcode = result.scalars().first()
    while short_id == shortcode:
        short_id = generate_short_id(long_url)

    short_url = URL + short_id
    return short_url

@app.get("/")
async def home():
    return {
        "Message" : "Ok" 
    }

@app.get("/{shortcode}")
def get_shortcode(shortcode : str, request : Request, db : Annotated[Session, Depends(get_db)]):
    result = db.execute(
        select(models.Links.long_url).
        where(or_(    
            models.Links.shortcode == (URL + shortcode),
            models.Links.custom_alias == shortcode)
    ))
    long_url = result.scalars().first()

    if not long_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid shortcode"
        )

    result = db.execute(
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
    click(request,now, shortcode , db)
    return RedirectResponse(url= long_url, status_code = status.HTTP_302_FOUND)


def click(request : Request, now , shortcode , db : Annotated[Session, Depends(get_db)]):
    result = db.execute(
        select(models.Links.link_id).where(or_(
            models.Links.shortcode == (URL + shortcode),
            models.Links.custom_alias == shortcode
    )))
    link_id = result.scalars().first()

    data = models.Clicks(
        link_id = link_id,
        timestamp = now,
        ip = request.client.host if request.client else None,
        user_agent = request.headers.get("user-agent")
    )

    db.add(data)
    db.commit()
    db.refresh(data)


@app.get("/api/urls", response_model=list[UrlResponse])
def get_all_urls(db : Annotated[Session, Depends(get_db)]):
    result = db.execute(
        select(models.Links)
    )

    links = result.scalars().all()
    return links

@app.post("/api/create_url", response_model = UrlResponse)
def get_new_url(UrlCreate : UrlCreate, db : Annotated[Session, Depends(get_db)]):
    original_url = UrlCreate.long_url
    if not original_url.startswith("https://"):
        original_url = f"https://{original_url}"

    result = db.execute(
        select(models.Links).where(models.Links.long_url == original_url)
    )

    long_url = result.scalars().first()
    if long_url:
        return long_url

    alias = UrlCreate.custom_alias
    if alias != None:
        result = db.execute(
            select(models.Links.custom_alias).where(models.Links.custom_alias == alias)
        )

        custom_alias = result.scalars().first()
        if custom_alias:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Custom alias already taken"
            )

    new_link = models.Links(
        long_url = original_url,
        shortcode = generate_short_url(original_url, db),
        custom_alias = UrlCreate.custom_alias,
        status = UrlCreate.status
    )

    db.add(new_link)
    db.commit()
    db.refresh(new_link)

    return new_link


@app.patch("/api/update/{id}/partial", response_model=UrlResponse)
def update_url_partial(id : int, link_data :UrlUpdate, db:Annotated[Session, Depends(get_db)]):
    result = db.execute(
        select(models.Links).where(models.Links.link_id == id)
    )
    link = result.scalars().first()

    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid Link id"
        )

    new_alias = link_data.custom_alias
    if new_alias:
        result = db.execute(
            select(models.Links).where(models.Links.custom_alias == new_alias)
        )

        alias = result.scalars().first()
        if alias:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Custom alias not available"
            )

    update_data = link_data.model_dump(exclude_unset=True)

    for field , val in update_data.items():
        setattr(link , field, val)

    db.commit()
    db.refresh(link)
    return link

    

@app.delete("/api/delete/{id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_url(id : int , db : Annotated[Session, Depends(get_db)]):
    result = db.execute(
        select(models.Links).where(models.Links.link_id == id)
    )
    link = result.scalars().first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid link id"
        )

    db.delete(link)
    db.commit()

    return {
        "Message" : "Deleted"
    }

@app.get("/api/stats/{id}")
def stats(id : int , db: Annotated[Session, Depends(get_db)]):
    result = db.execute(
        select(models.Links).where(models.Links.link_id == id)
    )
    link = result.scalars().first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link not found"
        )

    result = db.execute(
        select(func.count(models.Clicks.ip)).  # func.count used on ip column to get total clicks on a link
        where(models.Clicks.link_id == id)
    )
    total = result.scalar()

    result = db.execute(
        select(func.count(distinct(models.Clicks.ip))). # distinct used on ip column to get all the unique clicks
        where(models.Clicks.link_id == id)
    )
    unique = result.scalar()

    result = db.execute(
        select(
            func.count(models.Clicks.ip)
            .where(models.Clicks.timestamp)
        )
    )

    return {
        "Total Clicks" : total,
        "Unique Clicks" : unique
    }

@app.exception_handler(StarletteHTTPException)
async def general_http_exception_handler(request : Request, exception : StarletteHTTPException):
    return await http_exception_handler(request, exception)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request : Request, exception : RequestValidationError):
    return await request_validation_exception_handler(request, exception)
