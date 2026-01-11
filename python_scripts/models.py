"""
KOLESTECH MODELS
SQLAlchemy модели для базы данных
"""

from datetime import datetime
from typing import List, Optional
import uuid

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Float, Text, ForeignKey, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from pydantic import BaseModel, EmailStr, validator

Base = declarative_base()

# ===== SQLAlchemy Модели =====

class User(Base):
    """Модель пользователя"""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    email_verified = Column(Boolean, default=False)
    verified_at = Column(DateTime, nullable=True)
    name = Column(String, nullable=False)
    telegram = Column(String, nullable=True)
    password_hash = Column(String, nullable=False)
    plan = Column(String, default="free")
    timezone = Column(String, default="Europe/Moscow")
    language = Column(String, default="ru")
    
    # Статистика
    posts_count = Column(Integer, default=0)
    downloads_count = Column(Integer, default=0)
    ai_requests_today = Column(Integer, default=0)
    ai_requests_total = Column(Integer, default=0)
    
    # Настройки
    settings = Column(JSON, default=dict)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    
    # Даты
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)
    
    # Связи
    downloads = relationship("Download", back_populates="user", cascade="all, delete-orphan")
    ai_generations = relationship("AIGeneration", back_populates="user", cascade="all, delete-orphan")
    scheduled_posts = relationship("ScheduledPost", back_populates="user", cascade="all, delete-orphan")
    channels = relationship("Channel", back_populates="user", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="user", cascade="all, delete-orphan")

class Download(Base):
    """Модель загрузки видео"""
    __tablename__ = "downloads"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Данные загрузки
    url = Column(Text, nullable=False)
    format = Column(String, default="mp4")
    quality = Column(String, default="720")
    file_size = Column(String, nullable=True)
    file_path = Column(Text, nullable=True)
    
    # Статус
    status = Column(String, default="pending")  # pending, downloading, completed, failed
    progress = Column(Float, default=0.0)
    error_message = Column(Text, nullable=True)
    
    # Даты
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    
    # Связи
    user = relationship("User", back_populates="downloads")

class AIGeneration(Base):
    """Модель AI генерации"""
    __tablename__ = "ai_generations"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Запрос и ответ
    prompt = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    
    # Настройки
    tone = Column(String, default="casual")
    length = Column(String, default="medium")
    language = Column(String, default="ru")
    model = Column(String, default="gemini-2.0-flash")
    
    # Статистика
    tokens_used = Column(Integer, default=0)
    processing_time = Column(Float, default=0.0)
    
    # Даты
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Связи
    user = relationship("User", back_populates="ai_generations")

class Channel(Base):
    """Модель Telegram канала"""
    __tablename__ = "channels"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Данные канала
    username = Column(String, nullable=False)
    title = Column(String, nullable=False)
    channel_id = Column(String, nullable=True)  # ID канала в Telegram
    subscribers_count = Column(Integer, default=0)
    
    # API ключи
    api_id = Column(String, nullable=False)
    api_hash = Column(String, nullable=False)
    session_string = Column(Text, nullable=True)
    
    # Статус
    is_active = Column(Boolean, default=True)
    is_connected = Column(Boolean, default=False)
    last_sync = Column(DateTime, nullable=True)
    
    # Настройки
    settings = Column(JSON, default=dict)
    
    # Даты
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Связи
    user = relationship("User", back_populates="channels")
    scheduled_posts = relationship("ScheduledPost", back_populates="channel", cascade="all, delete-orphan")

class ScheduledPost(Base):
    """Модель запланированного поста"""
    __tablename__ = "scheduled_posts"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    channel_id = Column(Integer, ForeignKey("channels.id"), nullable=False)
    
    # Содержимое
    content = Column(Text, nullable=False)
    media_urls = Column(JSON, default=list)  # Список URL медиафайлов
    hashtags = Column(JSON, default=list)    # Список хештегов
    
    # Время публикации
    schedule_time = Column(DateTime, nullable=False)
    timezone = Column(String, default="Europe/Moscow")
    
    # Статус
    status = Column(String, default="scheduled")  # scheduled, publishing, published, failed, cancelled
    telegram_message_id = Column(String, nullable=True)
    
    # Статистика
    views = Column(Integer, default=0)
    reactions = Column(JSON, default=dict)
    
    # Ошибки
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    
    # Даты
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    published_at = Column(DateTime, nullable=True)
    
    # Связи
    user = relationship("User", back_populates="scheduled_posts")
    channel = relationship("Channel", back_populates="scheduled_posts")

class Payment(Base):
    """Модель платежа"""
    __tablename__ = "payments"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Данные платежа
    plan_id = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    currency = Column(String, default="USD")
    
    # Внешние системы
    external_id = Column(String, nullable=True)  # ID платежа в платежной системе
    provider = Column(String, default="telegram_stars")
    
    # Статус
    status = Column(String, default="pending")  # pending, processing, completed, failed, refunded
    payment_url = Column(Text, nullable=True)
    
    # Даты
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    
    # Связи
    user = relationship("User", back_populates="payments")

# ===== Pydantic Модели (для API) =====

class UserBase(BaseModel):
    """Базовая модель пользователя"""
    email: EmailStr
    name: str
    telegram: Optional[str] = None
    plan: str = "free"
    timezone: str = "Europe/Moscow"
    language: str = "ru"
    
    class Config:
        from_attributes = True

class UserCreate(UserBase):
    """Модель для создания пользователя"""
    password: str
    
    @validator('password')
    def password_strength(cls, v):
        if len(v) < 6:
            raise ValueError('Пароль должен быть не менее 6 символов')
        return v

class UserResponse(UserBase):
    """Модель ответа с пользователем"""
    id: int
    email_verified: bool
    posts_count: int
    downloads_count: int
    ai_requests_today: int
    ai_requests_total: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class DownloadBase(BaseModel):
    """Базовая модель загрузки"""
    url: str
    format: str = "mp4"
    quality: str = "720"

class DownloadResponse(DownloadBase):
    """Модель ответа с загрузкой"""
    id: int
    user_id: int
    status: str
    progress: float
    file_size: Optional[str]
    file_path: Optional[str]
    created_at: datetime
    completed_at: Optional[datetime]
    
    class Config:
        from_attributes = True

class AIGenerationBase(BaseModel):
    """Базовая модель AI генерации"""
    prompt: str
    tone: str = "casual"
    length: str = "medium"
    language: str = "ru"

class AIGenerationResponse(AIGenerationBase):
    """Модель ответа с AI генерацией"""
    id: int
    user_id: int
    response: str
    model: str
    tokens_used: int
    processing_time: float
    created_at: datetime
    
    class Config:
        from_attributes = True

class ChannelBase(BaseModel):
    """Базовая модель канала"""
    username: str
    title: str
    api_id: str
    api_hash: str

class ChannelResponse(ChannelBase):
    """Модель ответа с каналом"""
    id: int
    user_id: int
    channel_id: Optional[str]
    subscribers_count: int
    is_active: bool
    is_connected: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class ScheduledPostBase(BaseModel):
    """Базовая модель запланированного поста"""
    channel_id: int
    content: str
    schedule_time: datetime
    media_urls: List[str] = []
    hashtags: List[str] = []

class ScheduledPostResponse(ScheduledPostBase):
    """Модель ответа с запланированным постом"""
    id: int
    user_id: int
    status: str
    timezone: str
    telegram_message_id: Optional[str]
    views: int
    reactions: Dict
    created_at: datetime
    updated_at: datetime
    published_at: Optional[datetime]
    
    class Config:
        from_attributes = True

class PaymentBase(BaseModel):
    """Базовая модель платежа"""
    plan_id: str
    amount: float
    currency: str = "USD"

class PaymentResponse(PaymentBase):
    """Модель ответа с платежом"""
    id: int
    user_id: int
    status: str
    external_id: Optional[str]
    provider: str
    payment_url: Optional[str]
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime]
    expires_at: Optional[datetime]
    
    class Config:
        from_attributes = True

# Модели для статистики
class UserStats(BaseModel):
    """Статистика пользователя"""
    total_posts: int = 0
    total_downloads: int = 0
    ai_requests_today: int = 0
    scheduled_posts: int = 0
    active_channels: int = 0
    plan: str = "free"

class GlobalStats(BaseModel):
    """Глобальная статистика"""
    total_users: int = 0
    total_posts: int = 0
    total_downloads: int = 0
    uptime: str = "99.9%"
    active_users: int = 0
    daily_posts: int = 0

# Модели для авторизации
class Token(BaseModel):
    """Модель токена"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600

class TokenData(BaseModel):
    """Данные в токене"""
    user_id: int
    email: str
    plan: str
    is_admin: bool = False
