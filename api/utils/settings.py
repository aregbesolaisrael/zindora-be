import os
from pydantic_settings import BaseSettings
from decouple import config
from pathlib import Path


# Use this to build paths inside the project
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Class to hold application's config values."""

    PYTHON_ENV: str = config("PYTHON_ENV", default="prod")
    SECRET_KEY: str = config("SECRET_KEY", default="supersecret")
    ALGORITHM: str = config("ALGORITHM", default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = config("ACCESS_TOKEN_EXPIRE_MINUTES", default=600, cast=int)
    JWT_REFRESH_EXPIRY: int = config("JWT_REFRESH_EXPIRY", default=30, cast=int)
    REFRESH_TOKEN_EXPIRE_DAYS: int = config("REFRESH_TOKEN_EXPIRE_DAYS", default=7, cast=int)

    APP_URL: str = config("APP_URL", default="")
    JOB_APP_URL: str = config("JOB_APP_URL", default="")
    FRONTEND_URL: str = config("FRONTEND_URL", default="http://localhost:5174")

    # Mail
    MAIL_USERNAME: str = config("MAIL_USERNAME", default="")
    MAIL_PASSWORD: str = config("MAIL_PASSWORD", default="")
    MAIL_FROM: str = config("MAIL_FROM", default="")
    MAIL_FROM_NAME: str = config("MAIL_FROM_NAME", default="Zindora")
    MAIL_PORT: int = config("MAIL_PORT", default=587, cast=int)
    MAIL_SERVER: str = config("MAIL_SERVER", default="")
    MAIL_TLS: bool = config("MAIL_TLS", default=True, cast=bool)

    # Database configurations
    DB_HOST: str = config("DB_HOST", default="localhost")
    DB_PORT: int = config("DB_PORT", default=5432, cast=int)
    DB_USER: str = config("DB_USER", default="postgres")
    DB_PASSWORD: str = config("DB_PASSWORD", default="")
    DB_NAME: str = config("DB_NAME", default="postgres")
    DB_TYPE: str = config("DB_TYPE", default="postgresql")
    DB_URL: str = config("DATABASE_URL", default=config("DB_URL", default=""))

    # OAuth
    GOOGLE_CLIENT_ID: str = config("GOOGLE_CLIENT_ID", default="")
    GOOGLE_CLIENT_SECRET: str = config("GOOGLE_CLIENT_SECRET", default="")
    APPLE_CLIENT_ID: str = config("APPLE_CLIENT_ID", default="")
    APPLE_CLIENT_SECRET: str = config("APPLE_CLIENT_SECRET", default="")
    APPLE_TEAM_ID: str = config("APPLE_TEAM_ID", default="")
    APPLE_KEY_ID: str = config("APPLE_KEY_ID", default="")

    # Payments
    FLUTTERWAVE_SECRET: str = config("FLUTTERWAVE_SECRET", default="")
    FLW_SECRET_HASH: str = config("FLW_SECRET_HASH", default="")
    STRIPE_SECRET: str = config("STRIPE_SECRET", default="")

    # AI / Media APIs
    OPENAI_API_KEY: str = config("OPENAI_API_KEY", default="")
    ASSEMBLYAI_API_KEY: str = config("ASSEMBLYAI_API_KEY", default="")
    OPENROUTER_API_KEY: str = config("OPENROUTER_API_KEY", default="")
    GOOEY_API_KEY: str = config("GOOEY_API_KEY", default="")
    DEEPGRAM_API_KEY: str = config("DEEPGRAM_API_KEY", default="")
    UNREAL_SPEECH_API_KEY: str = config("UNREAL_SPEECH_API_KEY", default="")
    REPLICATE_API_TOKEN: str = config("REPLICATE_API_TOKEN", default="")

    PIXABAY_API_KEY: str = config("PIXABAY_API_KEY", default="")
    UNSPLASH_ACCESS_KEY: str = config("UNSPLASH_ACCESS_KEY", default="")
    UNSPLASH_SECRET_KEY: str = config("UNSPLASH_SECRET_KEY", default="")
    PEXELS_API_KEY: str = config("PEXELS_API_KEY", default="")

    MINIO_ACCESS_KEY: str = config("MINIO_ACCESS_KEY", default="")
    MINIO_SECRET_KEY: str = config("MINIO_SECRET_KEY", default="")

    YOUTUBE_USERNAME: str = config("YOUTUBE_USERNAME", default="")
    YOUTUBE_PASSWORD: str = config("YOUTUBE_PASSWORD", default="")

    TWITTER_BEARER_TOKEN: str = config("TWITTER_BEARER_TOKEN", default="")
    TERMII_API_KEY: str = config("TERMII_API_KEY", default="")
    TERMII_SENDER_ID: str = config("TERMII_SENDER_ID", default="YourApp")
    TWILIO_ACCOUNT_SID: str = config("TWILIO_ACCOUNT_SID", default="")
    TWILIO_AUTH_TOKEN: str = config("TWILIO_AUTH_TOKEN", default="")
    TWILIO_PHONE_NUMBER: str = config("TWILIO_PHONE_NUMBER", default="")

    TEMP_DIR: str = os.path.join(
        Path(__file__).resolve().parent.parent.parent, "tmp", "media"
    )
    FRONTEND_MAGICLINK_URL: str = config("FRONTEND_MAGICLINK_URL", default="")

    @property
    def ACTIVATE_TOOL_TRACKING(self) -> bool:
        activate_tool_tracking_str = config("ACTIVATE_TOOL_TRACKING", default="True")
        return activate_tool_tracking_str.lower() in {"true", "1", "yes"}


settings = Settings()
