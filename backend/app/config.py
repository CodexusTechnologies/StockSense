from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every value can be set with an environment variable of the same name, prefixed SS_."""

    model_config = SettingsConfigDict(env_prefix="SS_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://stocksense@localhost/stocksense"
    jwt_secret: str = ""  # required, at least 32 characters
    token_hours: int = 12
    data_dir: Path = Path("data")
    public_url: str = "https://localhost:8443"  # what nodes use to reach this server
    cors_origins: str = ""
    web_dir: str = ""  # folder with the built dashboard, served at /

    mqtt_enabled: bool = True
    mqtt_host: str = "localhost"
    mqtt_port: int = 8883
    mqtt_public_host: str = ""  # broker address handed to nodes; defaults to mqtt_host
    mqtt_public_port: int = 8883
    mqtt_username: str = ""
    mqtt_password: str = ""
    mqtt_ca: str = ""  # CA file; empty = plain TCP, for tests only
    mqtt_dynsec: bool = True  # manage node logins through mosquitto's dynamic security plugin

    admin_email: str = ""
    admin_password: str = ""
    company_name: str = "My company"

    offline_after_s: int = 120
    forecast_every_s: int = 3600
    timescale: bool = True  # used when the extension is installed

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "StockSense <alerts@localhost>"
    smtp_tls: bool = True
    sms_url: str = "https://app.notify.lk/api/v1/send"  # Notify.lk, a Sri Lankan gateway
    sms_user_id: str = ""
    sms_api_key: str = ""
    sms_sender_id: str = "NotifyDEMO"
    whatsapp_url: str = "https://graph.facebook.com/v21.0"
    whatsapp_phone_id: str = ""
    whatsapp_token: str = ""
    whatsapp_template: str = "stocksense_alert"


settings = Settings()
