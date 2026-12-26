from typing import Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Otherwise an invalid value would print parts of the secrets to the logs.
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    database_url: str
    admin_password: str = Field(min_length=12)
    session_secret: str = Field(min_length=32)
    # Set to true when the app is served over HTTPS.
    cookie_secure: bool = False
    # Exact host names that may be monitored even though they resolve to private addresses.
    allowed_private_hosts: set[str] = set()
    # Alerts are sent here if set.
    webhook_url: str = ""
    # Older check results are deleted. The dashboard shows up to 7 days.
    retention_days: int = Field(default=30, ge=7)

    @model_validator(mode="after")
    def _no_example_secrets_in_public(self) -> Self:
        if self.cookie_secure and "local-dev-only" in self.admin_password + self.session_secret:
            raise ValueError("Replace the example password and secret before going public.")
        return self


settings = Settings()
