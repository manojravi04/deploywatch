from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    admin_password: str = Field(min_length=12)
    session_secret: str = Field(min_length=32)


settings = Settings()
