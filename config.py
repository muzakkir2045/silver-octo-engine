
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8"
    )
    database_url : str
    secret_key : SecretStr
    algorithm : str = "HS256"
    access_token_expire_minutes : int = 30
    url : str
    rate_limit_read_url_requests: int = 100
    rate_limit_create_url_requests: int = 20
    max_retries_create: int = 5

settings = Settings() # Loaded from .env file