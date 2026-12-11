
import models
import os
from datetime import datetime, timedelta, UTC, timezone
from typing import Annotated
from utils import generate_short_id, state
from fastapi import status , HTTPException, Depends, APIRouter
from schemas import UrlCreate, UrlResponse, UrlUpdate
from sqlalchemy import func , select, distinct
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from dotenv import load_dotenv
from database import get_db
from auth import CurrentUser
import secrets

load_dotenv()
URL = os.getenv("URL")
RATE_LIMIT_CREATE_URL_REQUESTS = os.getenv("RATE_LIMIT_CREATE_URL_REQUESTS")
MAX_RETRIES_CREATE = os.getenv("MAX_RETRIES_CREATE")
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
    now = datetime.now(UTC)
    result = await db.execute(
        select(models.Links.creation_date)
        .where(models.Links.user_id == current_user.id)
        .filter(models.Links.creation_date >= now - timedelta(seconds=60))
        .order_by(models.Links.creation_date).limit(20)
    )
    rows = result.scalars().all()
    c = len(rows)
    if c == RATE_LIMIT_CREATE_URL_REQUESTS:
        diff = (rows[0] + timedelta(seconds=60)).replace(tzinfo=timezone.utc) - now
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail= f"Too many requests, try again after {diff.total_seconds()} seconds"
        )

    long_url = UrlCreate.long_url
    if not long_url.startswith("https://"):
        long_url = f"https://{long_url}"

    existing_result = await db.execute(
            select(models.Links).where(
                models.Links.user_id == current_user.id,
                models.Links.long_url == long_url,
            )
        )
    existing = existing_result.scalars().first()
    if existing:
        return existing
    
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
    for attempt in range(MAX_RETRIES_CREATE):
        salt = "" if attempt == 0 else secrets.token_hex(4)
        short_id = generate_short_id(long_url=long_url, creator_key=current_user.id, salt=salt)

        new_link = models.Links(
            user_id = current_user.id,
            long_url = long_url,
            shortcode = short_id,
            custom_alias = UrlCreate.custom_alias,
            status = UrlCreate.status
        )

        db.add(new_link)
        try:
            await db.commit()
            await db.refresh(new_link)
            return new_link
        except IntegrityError:
            await db.rollback()
            raced_result = await db.execute(
                select(models.Links).where(
                    models.Links.user_id == current_user.id,
                    models.Links.long_url == long_url,
                )
            )
            raced = raced_result.scalars().first()
            if raced:
                return raced

    raise RuntimeError("Failed to generate a unique shortcode after max retries")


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

    new_status = link_data.status
    if new_status:
        change = (link.status.split(".")[0], new_status)
        if not state(change):
            raise HTTPException(
                status_code=status.HTTP_406_NOT_ACCEPTABLE,
                detail="Cannot change a link from Expired"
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
