
import models
import os
from datetime import datetime, timedelta
from typing import Annotated
from utils import generate_short_id
from fastapi import status , HTTPException, Depends, APIRouter
from schemas import UrlCreate, UrlResponse, UrlUpdate
from sqlalchemy import func , select, distinct
from sqlalchemy.ext.asyncio import AsyncSession
from dotenv import load_dotenv
from database import get_db
from auth import CurrentUser

load_dotenv()

URL = os.getenv("URL")

router = APIRouter()

@router.get("/all", response_model=list[UrlResponse])
async def get_all_urls(current_user: CurrentUser, db : Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(
        select(models.Links).where(models.Links.user_id == current_user.id)
    )
    links = result.scalars().all()
    return links

@router.post("/create", response_model = UrlResponse, status_code=status.HTTP_201_CREATED)
async def get_new_url(current_user: CurrentUser, UrlCreate : UrlCreate, db : Annotated[AsyncSession, Depends(get_db)]):
    now = datetime.now()
    result = await db.execute(
        select(models.Links.creation_date)
        .where(models.Links.user_id == current_user.id)
        .filter(models.Links.creation_date >= now - timedelta(seconds=60))
        .order_by(models.Links.creation_date).limit(20)
    )
    rows = result.scalars().all()
    c = len(rows)
    if c == 20:
        diff = (rows[0] + timedelta(seconds=60)) - now
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail= f"Too many requests, try again after {diff.total_seconds()} seconds"
        )

    original_url = UrlCreate.long_url
    if not original_url.startswith("https://"):
        original_url = f"https://{original_url}"

    result = await db.execute(
        select(models.Links).where(models.Links.long_url == original_url)
    )

    long_url = result.scalars().first()
    if long_url:
        return long_url

    alias = UrlCreate.custom_alias
    if alias != None:
        result = await db.execute(
            select(models.Links.custom_alias).where(models.Links.custom_alias == alias)
        )

        custom_alias = result.scalars().first()
        if custom_alias:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Custom alias already taken"
            )

    new_link = models.Links(
        user_id = current_user.id,
        long_url = original_url,
        shortcode = await generate_short_url(original_url, db),
        custom_alias = UrlCreate.custom_alias,
        status = UrlCreate.status
    )

    db.add(new_link)
    await db.commit()
    await db.refresh(new_link)

    return new_link


@router.patch("/update/{id}/partial", response_model=UrlResponse)
async def update_url_partial(current_user: CurrentUser, id : int, link_data :UrlUpdate, db:Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(
        select(models.Links).where(models.Links.user_id == current_user.id)
    )
    user_id = result.scalars().first()
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="unauthorized user"
        )

    result = await db.execute(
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
        result = await db.execute(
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

    await db.commit()
    await db.refresh(link)
    return link

    

@router.delete("/delete/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_url(current_user: CurrentUser, id : int , db : Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(
        select(models.Links).where(
            models.Links.link_id == id,
            models.Links.user_id == current_user.id   
        )
    )

    link = result.scalars().first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link not found"
        )

    await db.delete(link)
    await db.commit()

    return {
        "Message" : "Deleted"
    }

@router.get("/stats/{id}")
async def stats(current_user : CurrentUser, id : int , db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(
        select(models.Links).where(
            models.Links.link_id == id,
            models.Links.user_id == current_user.id
        )
    )
    link = result.scalars().first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link not found"
        )

    result = await db.execute(
        select(func.count(models.Clicks.ip)).  # func.count used on ip column to get total clicks on a link
        where(models.Clicks.link_id == id, models.Links.user_id == current_user.id)
    )
    total = result.scalar()

    result = await db.execute(
        select(func.count(distinct(models.Clicks.ip))). # distinct used on ip column to get all the unique clicks
        where(models.Clicks.link_id == id, models.Links.user_id == current_user.id)
    )
    unique = result.scalar()

    result = await db.execute(
        select(
            func.date(models.Clicks.timestamp).label("Day"), #  gets the date from teh timestamp
            func.count(models.Clicks.link_id).label("Total Clicks"), # counts the no pf rows
            func.count(distinct(models.Clicks.ip)).label("Unique Clicks")
        ).where(models.Clicks.link_id == id, models.Links.user_id == current_user.id) # condition whihc checks only a certain link
        .group_by(func.date(models.Clicks.timestamp)) # groups the records based on date
    )

    data = result.mappings().all()

    return {
        "Total Clicks" : total,
        "Unique Clicks" : unique,
        "data" : data
    }


async def generate_short_url(long_url, db : Annotated[AsyncSession, Depends(get_db)]):
    short_id = generate_short_id(long_url)
    result = await db.execute(
        select(models.Links).where(models.Links.shortcode == short_id)
    )
    shortcode = result.scalars().first()
    while short_id == shortcode:
        short_id = generate_short_id(long_url)

    short_url = URL + short_id
    return short_url