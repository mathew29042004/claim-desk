from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_prefix="CLAIMDESK_", extra="ignore"
    )

    environment: str = "dev"
    log_level: str = "INFO"
    jwt_secret: SecretStr = Field(min_length=32)
    token_minutes: int = 60
    demo_password: SecretStr = Field(min_length=8)
    stream_keepalive_seconds: float = 20

    database_url: SecretStr
    # prints all SQL, useful to spot N+1 queries
    database_echo: bool = False
    # alembic has its own role because the api role can't change tables
    migration_url: SecretStr | None = None

    # uploaded receipts are saved here, outside the web folder
    receipts_dir: str = "receipts"

    max_failed_logins: int = 5
    lock_minutes: int = 15
    outbox_seconds: float = 3

    @field_validator("jwt_secret", "demo_password")
    @classmethod
    def not_the_example(cls, value: SecretStr) -> SecretStr:
        if value.get_secret_value().startswith("change-me"):
            raise ValueError("change the example value in .env")
        return value
