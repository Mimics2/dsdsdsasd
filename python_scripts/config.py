"""
KOLESTECH CONFIGURATION
Конфигурационный файл для AI автоматизации контента
"""

import os
from pathlib import Path
from typing import Dict, List, Optional, Union
from pydantic_settings import BaseSettings
from pydantic import Field, validator
import secrets

# Базовые пути
BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
ASSETS_DIR = BASE_DIR / "assets"
HTML_DIR = BASE_DIR / "html_pages"
SCRIPTS_DIR = BASE_DIR / "python_scripts"


class Settings(BaseSettings):
    """Основные настройки приложения"""
    
    # ===== ОСНОВНЫЕ НАСТРОЙКИ =====
    APP_NAME: str = "KolesTech"
    APP_VERSION: str = "2026.1.0"
    DEBUG: bool = True
    SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    
    # ===== БАЗА ДАННЫХ =====
    DATABASE_URL: str = "sqlite+aiosqlite:///./koles-tech.db"
    DATABASE_POOL_SIZE: int = 5
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_ECHO: bool = False
    
    # ===== TELEGRAM НАСТРОЙКИ =====
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_API_ID: str = ""
    TELEGRAM_API_HASH: str = ""
    TELEGRAM_SESSION_NAME: str = "koles-tech-bot"
    TELEGRAM_STARS_CHANNEL: str = "@koles_tech_premium"
    
    # ===== GEMINI AI НАСТРОЙКИ =====
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    GEMINI_MAX_TOKENS: int = 2048
    GEMINI_TEMPERATURE: float = 0.7
    
    # Для ротации API ключей
    GEMINI_API_KEYS: List[str] = []
    GEMINI_RATE_LIMIT: int = 3  # Запросов в час на ключ
    GEMINI_REQUEST_TIMEOUT: int = 30
    
    # ===== YOUTUBE DL НАСТРОЙКИ =====
    YTDLP_FORMAT: str = "best[height<=720]/best"  # 720p максимум для бесплатного тарифа
    YTDLP_PATH: str = str(BASE_DIR / "downloads")
    YTDLP_MAX_SIZE: int = 200 * 1024 * 1024  # 200MB
    YTDLP_TIMEOUT: int = 300  # 5 минут
    
    # ===== ТАРИФЫ И ЛИМИТЫ =====
    PLANS: Dict[str, Dict] = {
        "free": {
            "name": "Бесплатный",
            "price": 0,
            "channels": 1,
            "posts_per_month": 3,
            "video_quality": "720p",
            "ai_requests_per_day": 3,
            "download_size_limit": 200,  # MB
            "features": ["basic_scheduler", "video_downloader"]
        },
        "standard": {
            "name": "Standard",
            "price": 5,
            "channels": 3,
            "posts_per_month": 8,
            "video_quality": "1080p",
            "ai_requests_per_day": 6,
            "download_size_limit": 500,  # MB
            "features": ["advanced_scheduler", "video_downloader", "ai_copilot"]
        },
        "pro": {
            "name": "Professional",
            "price": 15,
            "channels": -1,  # Безлимит
            "posts_per_month": -1,  # Безлимит
            "video_quality": "2K",
            "ai_requests_per_day": 20,
            "download_size_limit": 2000,  # MB
            "features": ["all_features", "priority_support", "api_access"]
        }
    }
    
    # ===== ОПЛАТА =====
    PAYMENT_PROVIDER: str = "telegram_stars"  # или "cryptopay"
    CRYPTOPAY_API_KEY: str = ""
    CRYPTOPAY_API_URL: str = "https://pay.crypt.bot/api"
    CRYPTOPAY_WEBHOOK_SECRET: str = ""
    
    # ===== БЕЗОПАСНОСТЬ =====
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # Защита от DDoS
    RATE_LIMIT_REQUESTS: int = 100  # Запросов в минуту
    RATE_LIMIT_WINDOW: int = 60  # Секунды
    DDOS_PROTECTION_ENABLED: bool = True
    
    # SQL инъекции
    SQL_INJECTION_PROTECTION: bool = True
    MAX_QUERY_LENGTH: int = 1000
    
    # ===== КЭШИРОВАНИЕ =====
    REDIS_URL: str = "redis://localhost:6379/0"
    CACHE_TTL: int = 300  # 5 минут
    USER_CACHE_TTL: int = 1800  # 30 минут
    
    # ===== ЛОГИРОВАНИЕ =====
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = str(LOG_DIR / "koles-tech.log")
    LOG_MAX_SIZE: int = 10 * 1024 * 1024  # 10MB
    LOG_BACKUP_COUNT: int = 5
    
    # ===== EMAIL НАСТРОЙКИ =====
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "noreply@koles-tech.ru"
    EMAIL_VERIFICATION_URL: str = "https://koles-tech.ru/api/v1/auth/verify/"
    EMAIL_RESET_URL: str = "https://koles-tech.ru/auth/reset/"
    
    # ===== ПУТИ И ДИРЕКТОРИИ =====
    UPLOAD_DIR: str = str(BASE_DIR / "uploads")
    TEMP_DIR: str = str(BASE_DIR / "temp")
    STATIC_DIR: str = str(BASE_DIR)
    MEDIA_DIR: str = str(BASE_DIR / "media")
    
    # ===== API НАСТРОЙКИ =====
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: List[str] = [
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "https://koles-tech.ru",
        "https://www.koles-tech.ru"
    ]
    
    # ===== НАСТРОЙКИ ПО УМОЛЧАНИЮ =====
    DEFAULT_TIMEZONE: str = "Europe/Moscow"
    DEFAULT_LANGUAGE: str = "ru"
    DEFAULT_CURRENCY: str = "USD"
    
    # ===== РАСПИСАНИЕ =====
    SCHEDULER_CHECK_INTERVAL: int = 60  # секунды
    SCHEDULER_MAX_RETRIES: int = 3
    SCHEDULER_RETRY_DELAY: int = 300  # секунды
    
    # ===== ЛИМИТЫ =====
    MAX_FILE_SIZE: int = 100 * 1024 * 1024  # 100MB
    MAX_VIDEO_DURATION: int = 3600  # 1 час
    MAX_AI_PROMPT_LENGTH: int = 1000
    MAX_POST_CONTENT_LENGTH: int = 4096
    
    # Валидаторы
    @validator("GEMINI_API_KEYS", pre=True)
    def validate_gemini_keys(cls, v):
        if isinstance(v, str):
            return [key.strip() for key in v.split(",") if key.strip()]
        return v or []
    
    @validator("DATABASE_URL")
    def validate_database_url(cls, v, values):
        if v.startswith("sqlite") and not v.endswith(".db"):
            v = "sqlite+aiosqlite:///./koles-tech.db"
        return v
    
    @validator("CORS_ORIGINS", pre=True)
    def validate_cors_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


def get_settings() -> Settings:
    """Получить экземпляр настроек"""
    return Settings()


# Глобальный экземпляр настроек
settings = get_settings()

# Утилиты
def ensure_directories():
    """Создать необходимые директории"""
    directories = [
        LOG_DIR,
        ASSETS_DIR,
        HTML_DIR,
        SCRIPTS_DIR,
        Path(settings.YTDLP_PATH),
        Path(settings.UPLOAD_DIR),
        Path(settings.TEMP_DIR),
        Path(settings.MEDIA_DIR),
        ASSETS_DIR / "icons",
        ASSETS_DIR / "fonts",
    ]
    
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)


def print_config_summary():
    """Вывести сводку конфигурации"""
    summary = f"""
    ╔══════════════════════════════════════════════════════╗
    ║                    KOLESTECH CONFIG                  ║
    ╠══════════════════════════════════════════════════════╣
    ║ • App: {settings.APP_NAME:43} ║
    ║ • Version: {settings.APP_VERSION:40} ║
    ║ • Debug: {settings.DEBUG:42} ║
    ║ • Database: {settings.DATABASE_URL.split('://')[0]:40} ║
    ║ • AI Model: {settings.GEMINI_MODEL:40} ║
    ║ • Email: {'Configured' if settings.SMTP_USER else 'Not configured':40} ║
    ║ • Payment: {settings.PAYMENT_PROVIDER:40} ║
    ║ • DDoS Protection: {settings.DDOS_PROTECTION_ENABLED:36} ║
    ╚══════════════════════════════════════════════════════╝
    """
    print(summary)


if __name__ == "__main__":
    # При запуске скрипта создаем директории и выводим конфиг
    ensure_directories()
    print_config_summary()
