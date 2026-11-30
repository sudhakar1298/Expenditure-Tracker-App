import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "GPay Expense Tracker API"
    API_V1_STR: str = "/api/v1"

    # Device-bound request signing. Deploy with authentication disabled, pair
    # the phone once, then enable enforcement in Render.
    DEVICE_AUTH_ENABLED: bool = os.getenv("DEVICE_AUTH_ENABLED", "false").lower() == "true"
    DEVICE_PAIRING_CODE: str = os.getenv("DEVICE_PAIRING_CODE", "")
    DEVICE_SIGNATURE_MAX_AGE_SECONDS: int = int(
        os.getenv("DEVICE_SIGNATURE_MAX_AGE_SECONDS", "300")
    )

    class Config:
        case_sensitive = True

settings = Settings()
