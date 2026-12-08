

from pydantic import BaseModel, ConfigDict, Field, EmailStr
from datetime import datetime
from enum import Enum

class status_state(str, Enum):
    Active = "Active"
    Disabled = "Disabled"
    Expired = "Expired"

class UserBase(BaseModel):
    username : str = Field(min_length=1, max_length=50)
    email : EmailStr = Field(max_length=120)

class UserCreate(UserBase):
    password : str = Field(min_length=8)

class UserResponse(UserBase):
    model_config = ConfigDict(from_attributes=True)
    id : int
    date : datetime

class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=50) 
    email: EmailStr | None = Field(default=None, max_length=120)

class Token(BaseModel):
    access_token : str
    token_type : str 


class UrlBase(BaseModel):
    long_url : str
    custom_alias : str | None = Field(default=None)
    status : status_state = "Active"    
    
    
class UrlCreate(UrlBase):
    pass

class UrlResponse(UrlBase):
    model_config = ConfigDict(from_attributes = True)

    user_id : int
    link_id : int
    shortcode : str
    creation_date : datetime
    expiration_date : datetime

class UrlUpdate(BaseModel):
    custom_alias : str | None = Field(default=None)
    status : status_state | None = None 

