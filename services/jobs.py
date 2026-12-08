

import models
from datetime import datetime , timezone
from sqlalchemy import update
from database import AsyncSessionLocal

async def update_expired_links():
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            update(models.Links)
            .where(models.Links.expiration_date < now)
            .values(status = "Expired")
        )
        await db.commit()
