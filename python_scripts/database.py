"""
KOLESTECH DATABASE
Модуль для работы с базой данных
"""

import asyncio
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from contextlib import asynccontextmanager

import sqlalchemy
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Float, Text, ForeignKey, JSON
import aiosqlite
import asyncpg

from config import settings
from models import User, Download, AIGeneration, ScheduledPost, Channel, Payment

Base = declarative_base()

class Database:
    """Класс для работы с базой данных"""
    
    def __init__(self):
        self.engine = None
        self.SessionLocal = None
        self._init_database()
    
    def _init_database(self):
        """Инициализация подключения к базе данных"""
        if settings.DATABASE_URL.startswith("sqlite"):
            self.engine = create_async_engine(
                settings.DATABASE_URL,
                echo=settings.DATABASE_ECHO,
                future=True
            )
        elif settings.DATABASE_URL.startswith("postgresql"):
            self.engine = create_async_engine(
                settings.DATABASE_URL,
                echo=settings.DATABASE_ECHO,
                pool_size=settings.DATABASE_POOL_SIZE,
                max_overflow=settings.DATABASE_MAX_OVERFLOW
            )
        else:
            raise ValueError(f"Неподдерживаемый тип БД: {settings.DATABASE_URL}")
        
        self.SessionLocal = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False
        )
    
    @asynccontextmanager
    async def get_session(self):
        """Контекстный менеджер для сессии БД"""
        session = self.SessionLocal()
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
    
    async def init_db(self):
        """Инициализация таблиц в базе данных"""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    
    # ===== ПОЛЬЗОВАТЕЛИ =====
    async def create_user(self, user_data: Dict) -> User:
        """Создать нового пользователя"""
        async with self.get_session() as session:
            user = User(**user_data)
            session.add(user)
            await session.commit()
            await session.refresh(user)
            return user
    
    async def get_user(self, user_id: int) -> Optional[User]:
        """Получить пользователя по ID"""
        async with self.get_session() as session:
            return await session.get(User, user_id)
    
    async def get_user_by_email(self, email: str) -> Optional[User]:
        """Получить пользователя по email"""
        async with self.get_session() as session:
            result = await session.execute(
                sqlalchemy.select(User).where(User.email == email)
            )
            return result.scalar_one_or_none()
    
    async def update_user(self, user_id: int, updates: Dict) -> User:
        """Обновить данные пользователя"""
        async with self.get_session() as session:
            user = await session.get(User, user_id)
            if not user:
                raise ValueError(f"Пользователь {user_id} не найден")
            
            for key, value in updates.items():
                if hasattr(user, key):
                    setattr(user, key, value)
            
            user.updated_at = datetime.utcnow()
            await session.commit()
            await session.refresh(user)
            return user
    
    async def delete_user(self, user_id: int):
        """Удалить пользователя"""
        async with self.get_session() as session:
            user = await session.get(User, user_id)
            if user:
                await session.delete(user)
                await session.commit()
    
    async def verify_user_email(self, user_id: int):
        """Подтвердить email пользователя"""
        async with self.get_session() as session:
            user = await session.get(User, user_id)
            if user:
                user.email_verified = True
                user.verified_at = datetime.utcnow()
                await session.commit()
    
    # ===== ЗАГРУЗКИ ВИДЕО =====
    async def add_download_history(
        self,
        user_id: int,
        url: str,
        format: str,
        quality: str,
        file_size: str,
        file_path: str
    ) -> Download:
        """Добавить запись о загрузке видео"""
        async with self.get_session() as session:
            download = Download(
                user_id=user_id,
                url=url,
                format=format,
                quality=quality,
                file_size=file_size,
                file_path=file_path,
                status="completed"
            )
            session.add(download)
            await session.commit()
            await session.refresh(download)
            return download
    
    async def get_download_history(self, user_id: int, limit: int = 50) -> List[Download]:
        """Получить историю загрузок пользователя"""
        async with self.get_session() as session:
            result = await session.execute(
                sqlalchemy.select(Download)
                .where(Download.user_id == user_id)
                .order_by(Download.created_at.desc())
                .limit(limit)
            )
            return result.scalars().all()
    
    async def get_user_downloads_today(self, user_id: int) -> List[Download]:
        """Получить загрузки пользователя за сегодня"""
        today = datetime.utcnow().date()
        async with self.get_session() as session:
            result = await session.execute(
                sqlalchemy.select(Download)
                .where(
                    Download.user_id == user_id,
                    sqlalchemy.func.date(Download.created_at) == today
                )
            )
            return result.scalars().all()
    
    # ===== AI ГЕНЕРАЦИИ =====
    async def add_ai_history(
        self,
        user_id: int,
        prompt: str,
        response: str,
        tone: str,
        length: str,
        language: str,
        tokens_used: int
    ) -> AIGeneration:
        """Добавить запись о AI генерации"""
        async with self.get_session() as session:
            ai_gen = AIGeneration(
                user_id=user_id,
                prompt=prompt,
                response=response,
                tone=tone,
                length=length,
                language=language,
                tokens_used=tokens_used
            )
            session.add(ai_gen)
            await session.commit()
            await session.refresh(ai_gen)
            return ai_gen
    
    async def get_ai_history(self, user_id: int, limit: int = 50) -> List[AIGeneration]:
        """Получить историю AI генераций пользователя"""
        async with self.get_session() as session:
            result = await session.execute(
                sqlalchemy.select(AIGeneration)
                .where(AIGeneration.user_id == user_id)
                .order_by(AIGeneration.created_at.desc())
                .limit(limit)
            )
            return result.scalars().all()
    
    async def get_ai_requests_today(self, user_id: int) -> List[AIGeneration]:
        """Получить AI запросы пользователя за сегодня"""
        today = datetime.utcnow().date()
        async with self.get_session() as session:
            result = await session.execute(
                sqlalchemy.select(AIGeneration)
                .where(
                    AIGeneration.user_id == user_id,
                    sqlalchemy.func.date(AIGeneration.created_at) == today
                )
            )
            return result.scalars().all()
    
    # ===== ПЛАНИРОВЩИК =====
    async def add_scheduled_post(
        self,
        user_id: int,
        channel_id: int,
        content: str,
        schedule_time: datetime,
        media_urls: List[str] = None
    ) -> ScheduledPost:
        """Добавить запланированный пост"""
        async with self.get_session() as session:
            post = ScheduledPost(
                user_id=user_id,
                channel_id=channel_id,
                content=content,
                schedule_time=schedule_time,
                media_urls=media_urls or [],
                status="scheduled"
            )
            session.add(post)
            await session.commit()
            await session.refresh(post)
            return post
    
    async def get_scheduled_posts(
        self,
        user_id: int,
        status_filter: str = None,
        limit: int = 100
    ) -> List[ScheduledPost]:
        """Получить запланированные посты пользователя"""
        async with self.get_session() as session:
            query = sqlalchemy.select(ScheduledPost).where(
                ScheduledPost.user_id == user_id
            )
            
            if status_filter:
                query = query.where(ScheduledPost.status == status_filter)
            
            query = query.order_by(ScheduledPost.schedule_time.desc()).limit(limit)
            
            result = await session.execute(query)
            return result.scalars().all()
    
    async def update_post_status(self, post_id: int, status: str):
        """Обновить статус поста"""
        async with self.get_session() as session:
            post = await session.get(ScheduledPost, post_id)
            if post:
                post.status = status
                post.updated_at = datetime.utcnow()
                
                if status == "published":
                    post.published_at = datetime.utcnow()
                
                await session.commit()
    
    # ===== КАНАЛЫ =====
    async def add_channel(
        self,
        user_id: int,
        username: str,
        title: str,
        api_id: str,
        api_hash: str,
        session_string: str = None
    ) -> Channel:
        """Добавить канал"""
        async with self.get_session() as session:
            channel = Channel(
                user_id=user_id,
                username=username,
                title=title,
                api_id=api_id,
                api_hash=api_hash,
                session_string=session_string,
                is_active=True
            )
            session.add(channel)
            await session.commit()
            await session.refresh(channel)
            return channel
    
    async def get_user_channels(self, user_id: int) -> List[Channel]:
        """Получить каналы пользователя"""
        async with self.get_session() as session:
            result = await session.execute(
                sqlalchemy.select(Channel)
                .where(Channel.user_id == user_id, Channel.is_active == True)
                .order_by(Channel.created_at.desc())
            )
            return result.scalars().all()
    
    async def deactivate_channel(self, channel_id: int):
        """Деактивировать канал"""
        async with self.get_session() as session:
            channel = await session.get(Channel, channel_id)
            if channel:
                channel.is_active = False
                channel.updated_at = datetime.utcnow()
                await session.commit()
    
    # ===== ПЛАТЕЖИ =====
    async def create_payment(
        self,
        user_id: int,
        plan_id: str,
        amount: float,
        currency: str = "USD"
    ) -> Payment:
        """Создать запись о платеже"""
        async with self.get_session() as session:
            payment = Payment(
                user_id=user_id,
                plan_id=plan_id,
                amount=amount,
                currency=currency,
                status="pending"
            )
            session.add(payment)
            await session.commit()
            await session.refresh(payment)
            return payment
    
    async def update_payment_status(self, payment_id: int, status: str, external_id: str = None):
        """Обновить статус платежа"""
        async with self.get_session() as session:
            payment = await session.get(Payment, payment_id)
            if payment:
                payment.status = status
                payment.external_id = external_id
                payment.updated_at = datetime.utcnow()
                
                if status == "completed":
                    payment.completed_at = datetime.utcnow()
                    
                    # Обновляем тариф пользователя
                    user = await session.get(User, payment.user_id)
                    if user:
                        user.plan = payment.plan_id
                
                await session.commit()
    
    # ===== СТАТИСТИКА =====
    async def get_user_stats(self, user_id: int) -> Dict:
        """Получить статистику пользователя"""
        async with self.get_session() as session:
            # Количество постов
            posts_result = await session.execute(
                sqlalchemy.select(sqlalchemy.func.count(ScheduledPost.id))
                .where(ScheduledPost.user_id == user_id)
            )
            total_posts = posts_result.scalar() or 0
            
            # Количество загрузок
            downloads_result = await session.execute(
                sqlalchemy.select(sqlalchemy.func.count(Download.id))
                .where(Download.user_id == user_id)
            )
            total_downloads = downloads_result.scalar() or 0
            
            # AI запросы за сегодня
            today = datetime.utcnow().date()
            ai_today_result = await session.execute(
                sqlalchemy.select(sqlalchemy.func.count(AIGeneration.id))
                .where(
                    AIGeneration.user_id == user_id,
                    sqlalchemy.func.date(AIGeneration.created_at) == today
                )
            )
            ai_requests_today = ai_today_result.scalar() or 0
            
            # Запланированные посты
            scheduled_result = await session.execute(
                sqlalchemy.select(sqlalchemy.func.count(ScheduledPost.id))
                .where(
                    ScheduledPost.user_id == user_id,
                    ScheduledPost.status == "scheduled",
                    ScheduledPost.schedule_time > datetime.utcnow()
                )
            )
            scheduled_posts = scheduled_result.scalar() or 0
            
            # Активные каналы
            channels_result = await session.execute(
                sqlalchemy.select(sqlalchemy.func.count(Channel.id))
                .where(Channel.user_id == user_id, Channel.is_active == True)
            )
            active_channels = channels_result.scalar() or 0
            
            return {
                "total_posts": total_posts,
                "total_downloads": total_downloads,
                "ai_requests_today": ai_requests_today,
                "scheduled_posts": scheduled_posts,
                "active_channels": active_channels,
                "plan": None  # Будет заполнено из данных пользователя
            }
    
    async def get_total_users(self) -> int:
        """Получить общее количество пользователей"""
        async with self.get_session() as session:
            result = await session.execute(
                sqlalchemy.select(sqlalchemy.func.count(User.id))
            )
            return result.scalar() or 0
    
    async def get_total_posts(self) -> int:
        """Получить общее количество постов"""
        async with self.get_session() as session:
            result = await session.execute(
                sqlalchemy.select(sqlalchemy.func.count(ScheduledPost.id))
            )
            return result.scalar() or 0
    
    async def get_total_downloads(self) -> int:
        """Получить общее количество загрузок"""
        async with self.get_session() as session:
            result = await session.execute(
                sqlalchemy.select(sqlalchemy.func.count(Download.id))
            )
            return result.scalar() or 0
    
    async def close(self):
        """Закрыть соединение с базой данных"""
        if self.engine:
            await self.engine.dispose()

# Функция для получения экземпляра БД
async def get_db():
    """Зависимость для получения сессии БД"""
    db = Database()
    try:
        yield db
    finally:
        await db.close()
