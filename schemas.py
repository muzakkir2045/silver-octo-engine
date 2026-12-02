

from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime

"""
{    
    "shortcode" : {
        "original_url" : str,
        "custom_alias" : "optional",
        "creation_date" : str,
        "expiration_date" : str,
        "total_click_count" : int
    }
}
"""

class UrlBase(BaseModel):
    long_url : str
    custom_alias : str | None = Field(default=None)
    status : str = "Active"    
    
    
class UrlCreate(UrlBase):
    pass

class UrlResponse(UrlBase):
    model_config = ConfigDict(from_attributes = True)

    link_id : int
    shortcode : str
    creation_date : datetime
    expiration_date : datetime
    status : str

class UrlUpdate(BaseModel):
    custom_alias : str | None = Field(default=None)
    status : str | None = None 















    