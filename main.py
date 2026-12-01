
import models
from datetime import datetime, UTC
from typing import Annotated
from utils import generate_short_id
from fastapi import FastAPI, status , Header , Request, Depends
from fastapi.responses import RedirectResponse
from schemas import UrlCreate, UrlResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from database import Base, engine, get_db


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
        "Message" : "Ok" ,
    }

@app.get("/{shortcode}")
def get_shortcode(shortcode : str, request : Request, db : Annotated[Session, Depends(get_db)]):
    result = db.execute(
        select(models.Links.long_url).where(models.Links.shortcode == (URL + shortcode))
    )
    long_url = result.scalars().first()

    if not long_url:
        return RedirectResponse(url="/")
    now = datetime.now()

    click(request,now, shortcode , db)

    return RedirectResponse(url= long_url, status_code = status.HTTP_302_FOUND)


def click(request : Request, now , shortcode , db : Annotated[Session, Depends(get_db)]):
    result = db.execute(
        select(models.Links.link_id).where(models.Links.shortcode == (URL + shortcode))
    )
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


@app.get("/api/urls")
def get_all_urls():
    return {"Message" : "To be done"}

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


@app.delete("/api/delete/{id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_url(id : int , db : Annotated[Session, Depends(get_db)]):
    result = db.execute(
        select(models.Links).where(models.Links.link_id == id)
    )
    link = result.scalars().first()
    if not link:
        return {
            "Message" : "Invalid Id"
        }

    db.delete(link)
    db.commit()

    return {
        "Message" : "Deleted"
    }