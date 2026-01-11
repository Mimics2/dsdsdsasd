"""
KOLESTECH SCHEDULER
Модуль для планирования и публикации постов в Telegram
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
from contextlib import asynccontextmanager

import pytz
from telethon import TelegramClient, errors
from telethon.tl.types import InputPeerChannel, InputMediaPhoto, InputMediaDocument
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from config import settings
from database import Database
from models import ScheduledPost, Channel

logger = logging.getLogger(__name__)


class Scheduler:
    """Класс для планирования постов в Telegram"""
    
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self.clients = {}  # user_id -> client
        self.channels = {}  # channel_id -> channel_info
        self.running_tasks = {}
        self.db = None
        
        logger.info("Инициализирован Scheduler")
    
    async def initialize(self, db: Database):
        """Инициализировать планировщик с БД"""
        self.db = db
        await self._load_scheduled_posts()
        self.scheduler.start()
        logger.info("Планировщик запущен")
    
    async def _load_scheduled_posts(self):
        """Загрузить запланированные посты из БД"""
        if not self.db:
            return
        
        try:
            async with self.db.get_session() as session:
                # Получаем посты со статусом scheduled
                from sqlalchemy import select
                from sqlalchemy import and_
                
                stmt = select(ScheduledPost).where(
                    ScheduledPost.status == "scheduled",
                    ScheduledPost.schedule_time > datetime.utcnow()
                )
                
                result = await session.execute(stmt)
                posts = result.scalars().all()
                
                for post in posts:
                    await self._schedule_post_job(post)
                
                logger.info(f"Загружено {len(posts)} запланированных постов")
                
        except Exception as e:
            logger.error(f"Ошибка загрузки запланированных постов: {e}")
    
    async def connect_channel(
        self,
        user_id: int,
        channel_username: str,
        api_id: str,
        api_hash: str,
        session_string: str = None
    ) -> Dict[str, Any]:
        """Подключить Telegram канал"""
        
        try:
            # Создаем или получаем клиента
            client_key = f"{user_id}_{api_id}"
            if client_key not in self.clients:
                client = await self._create_client(api_id, api_hash, session_string)
                self.clients[client_key] = client
            
            client = self.clients[client_key]
            
            # Получаем информацию о канале
            entity = await client.get_entity(channel_username)
            
            if not entity:
                raise ValueError("Канал не найден")
            
            # Проверяем права на публикацию
            try:
                # Пытаемся отправить тестовое сообщение
                test_message = await client.send_message(
                    entity,
                    "🔧 Тестовое сообщение от KolesTech. Можно удалить."
                )
                await test_message.delete()
                
            except errors.ChatWriteForbiddenError:
                raise ValueError("Нет прав на публикацию в канале")
            
            channel_info = {
                'id': entity.id,
                'username': channel_username,
                'title': entity.title,
                'entity': entity,
                'client': client,
                'user_id': user_id,
                'connected_at': datetime.utcnow(),
                'subscribers': getattr(entity, 'participants_count', 0)
            }
            
            self.channels[entity.id] = channel_info
            
            # Сохраняем в БД
            if self.db:
                await self.db.add_channel(
                    user_id=user_id,
                    username=channel_username,
                    title=entity.title,
                    api_id=api_id,
                    api_hash=api_hash,
                    session_string=session_string
                )
            
            logger.info(f"Канал подключен: {channel_username} (ID: {entity.id})")
            
            return {
                'success': True,
                'channel_id': entity.id,
                'username': channel_username,
                'title': entity.title,
                'subscribers': channel_info['subscribers'],
                'connected_at': channel_info['connected_at'].isoformat()
            }
            
        except errors.FloodWaitError as e:
            raise ValueError(f"Превышен лимит запросов. Подождите {e.seconds} секунд")
        except errors.SessionPasswordNeededError:
            raise ValueError("Требуется двухфакторная аутентификация")
        except errors.PhoneNumberInvalidError:
            raise ValueError("Неверный номер телефона")
        except errors.PhoneCodeInvalidError:
            raise ValueError("Неверный код подтверждения")
        except errors.PhoneCodeExpiredError:
            raise ValueError("Код подтверждения просрочен")
        except Exception as e:
            logger.error(f"Ошибка подключения канала: {e}")
            raise ValueError(f"Ошибка подключения: {str(e)}")
    
    async def schedule_post(
        self,
        user_id: int,
        channel_id: int,
        content: str,
        schedule_time: datetime,
        media_urls: List[str] = None,
        hashtags: List[str] = None,
        timezone: str = "Europe/Moscow"
    ) -> Dict[str, Any]:
        """Запланировать пост"""
        
        try:
            # Проверяем доступ к каналу
            channel = self.channels.get(channel_id)
            if not channel or channel['user_id'] != user_id:
                raise ValueError("Канал не найден или доступ запрещен")
            
            # Проверяем время (не менее чем через 5 минут)
            min_time = datetime.utcnow() + timedelta(minutes=5)
            if schedule_time < min_time:
                raise ValueError("Время публикации должно быть хотя бы на 5 минут позже текущего времени")
            
            # Сохраняем в БД
            if self.db:
                post = await self.db.add_scheduled_post(
                    user_id=user_id,
                    channel_id=channel_id,
                    content=content,
                    schedule_time=schedule_time,
                    media_urls=media_urls or []
                )
                post_id = post.id
            else:
                post_id = len(self.running_tasks) + 1
            
            # Создаем задачу
            job_id = f"post_{user_id}_{channel_id}_{post_id}"
            
            # Учитываем часовой пояс
            tz = pytz.timezone(timezone)
            localized_time = schedule_time.replace(tzinfo=pytz.UTC).astimezone(tz)
            
            # Планируем задачу
            trigger = DateTrigger(run_date=localized_time)
            
            self.scheduler.add_job(
                func=self._publish_post_task,
                trigger=trigger,
                args=[post_id, user_id, channel_id, content, media_urls or [], hashtags or []],
                id=job_id,
                replace_existing=True,
                misfire_grace_time=300  # 5 минут на выполнение
            )
            
            self.running_tasks[post_id] = {
                'job_id': job_id,
                'status': 'scheduled',
                'scheduled_time': schedule_time,
                'user_id': user_id,
                'channel_id': channel_id
            }
            
            logger.info(f"Пост запланирован: ID {post_id} на {schedule_time}")
            
            return {
                'success': True,
                'post_id': post_id,
                'scheduled_time': schedule_time.isoformat(),
                'timezone': timezone,
                'job_id': job_id,
                'status': 'scheduled'
            }
            
        except Exception as e:
            logger.error(f"Ошибка планирования поста: {e}")
            raise ValueError(f"Ошибка планирования: {str(e)}")
    
    async def _publish_post_task(
        self,
        post_id: int,
        user_id: int,
        channel_id: int,
        content: str,
        media_urls: List[str],
        hashtags: List[str]
    ):
        """Задача публикации поста"""
        
        try:
            logger.info(f"Начинаю публикацию поста {post_id}")
            
            # Обновляем статус в БД
            if self.db:
                await self.db.update_post_status(post_id, "publishing")
            
            # Получаем канал и клиент
            channel = self.channels.get(channel_id)
            if not channel:
                raise ValueError(f"Канал {channel_id} не найден")
            
            client = channel['client']
            entity = channel['entity']
            
            # Добавляем хештеги к контенту
            if hashtags:
                content += "\n\n" + " ".join(hashtags)
            
            # Публикуем пост
            if media_urls:
                # С медиа
                await self._publish_with_media(client, entity, content, media_urls)
            else:
                # Только текст
                message = await client.send_message(entity, content)
                telegram_message_id = message.id
            
            # Обновляем статус
            if self.db:
                await self.db.update_post_status(post_id, "published")
            
            # Удаляем задачу из running_tasks
            if post_id in self.running_tasks:
                del self.running_tasks[post_id]
            
            logger.info(f"Пост {post_id} успешно опубликован")
            
        except Exception as e:
            logger.error(f"Ошибка публикации поста {post_id}: {e}")
            
            # Обновляем статус в БД
            if self.db:
                try:
                    async with self.db.get_session() as session:
                        from sqlalchemy import update
                        
                        stmt = update(ScheduledPost).where(
                            ScheduledPost.id == post_id
                        ).values(
                            status="failed",
                            error_message=str(e),
                            updated_at=datetime.utcnow()
                        )
                        
                        await session.execute(stmt)
                        await session.commit()
                except Exception as db_error:
                    logger.error(f"Ошибка обновления статуса поста: {db_error}")
    
    async def _publish_with_media(
        self,
        client: TelegramClient,
        entity: InputPeerChannel,
        content: str,
        media_urls: List[str]
    ):
        """Опубликовать пост с медиа"""
        
        # Загружаем медиа файлы
        media_objects = []
        
        for media_url in media_urls:
            try:
                if media_url.lower().endswith(('.jpg', '.jpeg', '.png', '.gif')):
                    # Фото
                    media = await client.upload_file(media_url)
                    media_objects.append(InputMediaPhoto(media))
                else:
                    # Документ или видео
                    media = await client.upload_file(media_url)
                    media_objects.append(InputMediaDocument(media))
            except Exception as e:
                logger.error(f"Ошибка загрузки медиа {media_url}: {e}")
                continue
        
        if media_objects:
            if len(media_objects) == 1:
                # Одно медиа
                await client.send_file(entity, media_objects[0], caption=content)
            else:
                # Альбом
                await client.send_file(entity, media_objects, caption=content)
    
    async def get_scheduled_posts(
        self,
        user_id: int,
        status_filter: str = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Получить запланированные посты пользователя"""
        
        if not self.db:
            return []
        
        try:
            posts = await self.db.get_scheduled_posts(user_id, status_filter, limit)
            
            result = []
            for post in posts:
                post_dict = {
                    'id': post.id,
                    'content': post.content[:100] + "..." if len(post.content) > 100 else post.content,
                    'full_content': post.content,
                    'schedule_time': post.schedule_time.isoformat() if post.schedule_time else None,
                    'status': post.status,
                    'channel_id': post.channel_id,
                    'media_count': len(post.media_urls or []),
                    'hashtags': post.hashtags or [],
                    'created_at': post.created_at.isoformat() if post.created_at else None,
                    'published_at': post.published_at.isoformat() if post.published_at else None,
                    'error_message': post.error_message
                }
                result.append(post_dict)
            
            return result
            
        except Exception as e:
            logger.error(f"Ошибка получения постов: {e}")
            return []
    
    async def cancel_post(self, user_id: int, post_id: int) -> bool:
        """Отменить запланированный пост"""
        
        try:
            # Проверяем права
            if self.db:
                async with self.db.get_session() as session:
                    from sqlalchemy import select
                    
                    stmt = select(ScheduledPost).where(
                        ScheduledPost.id == post_id,
                        ScheduledPost.user_id == user_id
                    )
                    
                    result = await session.execute(stmt)
                    post = result.scalar_one_or_none()
                    
                    if not post:
                        raise ValueError("Пост не найден или доступ запрещен")
                    
                    if post.status != "scheduled":
                        raise ValueError("Можно отменить только запланированные посты")
            
            # Удаляем задачу из планировщика
            if post_id in self.running_tasks:
                job_id = self.running_tasks[post_id]['job_id']
                self.scheduler.remove_job(job_id)
                del self.running_tasks[post_id]
            
            # Обновляем статус в БД
            if self.db:
                await self.db.update_post_status(post_id, "cancelled")
            
            logger.info(f"Пост {post_id} отменен")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка отмены поста: {e}")
            raise ValueError(f"Ошибка отмены: {str(e)}")
    
    async def edit_post(
        self,
        user_id: int,
        post_id: int,
        content: str = None,
        schedule_time: datetime = None,
        media_urls: List[str] = None,
        hashtags: List[str] = None
    ) -> bool:
        """Редактировать запланированный пост"""
        
        try:
            # Проверяем права и получаем пост
            if self.db:
                async with self.db.get_session() as session:
                    from sqlalchemy import select, update
                    
                    stmt = select(ScheduledPost).where(
                        ScheduledPost.id == post_id,
                        ScheduledPost.user_id == user_id
                    )
                    
                    result = await session.execute(stmt)
                    post = result.scalar_one_or_none()
                    
                    if not post:
                        raise ValueError("Пост не найден или доступ запрещен")
                    
                    if post.status != "scheduled":
                        raise ValueError("Можно редактировать только запланированные посты")
                    
                    # Обновляем пост
                    updates = {'updated_at': datetime.utcnow()}
                    if content is not None:
                        updates['content'] = content
                    if schedule_time is not None:
                        updates['schedule_time'] = schedule_time
                    if media_urls is not None:
                        updates['media_urls'] = media_urls
                    if hashtags is not None:
                        updates['hashtags'] = hashtags
                    
                    update_stmt = update(ScheduledPost).where(
                        ScheduledPost.id == post_id
                    ).values(**updates)
                    
                    await session.execute(update_stmt)
                    await session.commit()
            
            # Если изменилось время, перепланируем
            if schedule_time is not None and post_id in self.running_tasks:
                # Удаляем старую задачу
                job_id = self.running_tasks[post_id]['job_id']
                self.scheduler.remove_job(job_id)
                
                # Создаем новую
                new_job_id = f"post_{user_id}_{post.channel_id}_{post_id}"
                trigger = DateTrigger(run_date=schedule_time)
                
                self.scheduler.add_job(
                    func=self._publish_post_task,
                    trigger=trigger,
                    args=[post_id, user_id, post.channel_id, content or post.content,
                          media_urls or post.media_urls or [], hashtags or post.hashtags or []],
                    id=new_job_id,
                    replace_existing=True
                )
                
                self.running_tasks[post_id]['job_id'] = new_job_id
                self.running_tasks[post_id]['scheduled_time'] = schedule_time
            
            logger.info(f"Пост {post_id} отредактирован")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка редактирования поста: {e}")
            raise ValueError(f"Ошибка редактирования: {str(e)}")
    
    async def get_channel_stats(
        self,
        user_id: int,
        channel_id: int,
        days: int = 30
    ) -> Dict[str, Any]:
        """Получить статистику канала"""
        
        if not self.db:
            return {}
        
        try:
            async with self.db.get_session() as session:
                from sqlalchemy import select, func
                from datetime import datetime, timedelta
                
                start_date = datetime.utcnow() - timedelta(days=days)
                
                # Количество постов
                posts_stmt = select(func.count(ScheduledPost.id)).where(
                    ScheduledPost.user_id == user_id,
                    ScheduledPost.channel_id == channel_id,
                    ScheduledPost.created_at >= start_date
                )
                total_posts = (await session.execute(posts_stmt)).scalar() or 0
                
                # Опубликованные посты
                published_stmt = select(func.count(ScheduledPost.id)).where(
                    ScheduledPost.user_id == user_id,
                    ScheduledPost.channel_id == channel_id,
                    ScheduledPost.status == "published",
                    ScheduledPost.published_at >= start_date
                )
                published_posts = (await session.execute(published_stmt)).scalar() or 0
                
                # Неудачные посты
                failed_stmt = select(func.count(ScheduledPost.id)).where(
                    ScheduledPost.user_id == user_id,
                    ScheduledPost.channel_id == channel_id,
                    ScheduledPost.status == "failed",
                    ScheduledPost.created_at >= start_date
                )
                failed_posts = (await session.execute(failed_stmt)).scalar() or 0
                
                # Запланированные посты
                scheduled_stmt = select(func.count(ScheduledPost.id)).where(
                    ScheduledPost.user_id == user_id,
                    ScheduledPost.channel_id == channel_id,
                    ScheduledPost.status == "scheduled",
                    ScheduledPost.schedule_time >= datetime.utcnow()
                )
                scheduled_posts = (await session.execute(scheduled_stmt)).scalar() or 0
                
                # Средние просмотры (заглушка - в реальном проекте получаем из Telegram API)
                avg_views = 0
                
                return {
                    'total_posts': total_posts,
                    'published_posts': published_posts,
                    'failed_posts': failed_posts,
                    'scheduled_posts': scheduled_posts,
                    'success_rate': (published_posts / total_posts * 100) if total_posts > 0 else 0,
                    'avg_views': avg_views,
                    'period_days': days
                }
                
        except Exception as e:
            logger.error(f"Ошибка получения статистики канала: {e}")
            return {}
    
    async def _create_client(
        self,
        api_id: str,
        api_hash: str,
        session_string: str = None
    ) -> TelegramClient:
        """Создать Telegram клиент"""
        
        session_name = f"koles-tech_{api_id}"
        
        if session_string:
            # Используем существующую сессию
            client = TelegramClient(
                StringSession(session_string),
                int(api_id),
                api_hash
            )
        else:
            # Создаем новую сессию
            client = TelegramClient(
                session_name,
                int(api_id),
                api_hash
            )
        
        await client.start()
        return client
    
    async def _schedule_post_job(self, post: ScheduledPost):
        """Запланировать задачу для поста"""
        
        try:
            job_id = f"post_{post.user_id}_{post.channel_id}_{post.id}"
            
            # Проверяем, не прошло ли уже время
            if post.schedule_time < datetime.utcnow():
                # Помечаем как просроченный
                if self.db:
                    await self.db.update_post_status(post.id, "failed")
                return
            
            trigger = DateTrigger(run_date=post.schedule_time)
            
            self.scheduler.add_job(
                func=self._publish_post_task,
                trigger=trigger,
                args=[post.id, post.user_id, post.channel_id,
                      post.content, post.media_urls or [], post.hashtags or []],
                id=job_id,
                replace_existing=True,
                misfire_grace_time=300
            )
            
            self.running_tasks[post.id] = {
                'job_id': job_id,
                'status': 'scheduled',
                'scheduled_time': post.schedule_time,
                'user_id': post.user_id,
                'channel_id': post.channel_id
            }
            
        except Exception as e:
            logger.error(f"Ошибка планирования задачи для поста {post.id}: {e}")
    
    async def get_scheduler_stats(self) -> Dict[str, Any]:
        """Получить статистику планировщика"""
        
        jobs = self.scheduler.get_jobs()
        
        return {
            'total_jobs': len(jobs),
            'running_tasks': len(self.running_tasks),
            'connected_clients': len(self.clients),
            'connected_channels': len(self.channels),
            'next_run_time': str(jobs[0].next_run_time) if jobs else None,
            'scheduler_running': self.scheduler.running
        }
    
    async def close(self):
        """Закрыть планировщик и все соединения"""
        
        try:
            # Останавливаем планировщик
            if self.scheduler.running:
                self.scheduler.shutdown(wait=False)
            
            # Закрываем все клиенты Telegram
            for client_key, client in self.clients.items():
                try:
                    await client.disconnect()
                except Exception as e:
                    logger.error(f"Ошибка отключения клиента {client_key}: {e}")
            
            self.clients.clear()
            self.channels.clear()
            self.running_tasks.clear()
            
            logger.info("Scheduler закрыт")
            
        except Exception as e:
            logger.error(f"Ошибка закрытия Scheduler: {e}")


# Утилиты для работы со временем
def parse_schedule_time(
    time_str: str,
    timezone: str = "Europe/Moscow"
) -> Optional[datetime]:
    """Парсить время из строки"""
    
    try:
        tz = pytz.timezone(timezone)
        
        # Пробуем разные форматы
        formats = [
            "%Y-%m-%d %H:%M",
            "%Y-%m-%dT%H:%M",
            "%d.%m.%Y %H:%M",
            "%d/%m/%Y %H:%M"
        ]
        
        for fmt in formats:
            try:
                dt = datetime.strptime(time_str, fmt)
                localized = tz.localize(dt)
                return localized.astimezone(pytz.UTC).replace(tzinfo=None)
            except ValueError:
                continue
        
        return None
        
    except Exception as e:
        logger.error(f"Ошибка парсинга времени: {e}")
        return None


def validate_schedule_time(
    schedule_time: datetime,
    min_minutes: int = 5,
    max_days: int = 30
) -> bool:
    """Проверить валидность времени публикации"""
    
    now = datetime.utcnow()
    min_time = now + timedelta(minutes=min_minutes)
    max_time = now + timedelta(days=max_days)
    
    return min_time <= schedule_time <= max_time


# Предустановленные расписания
SCHEDULE_TEMPLATES = {
    "daily_morning": {
        "name": "Ежедневно утром",
        "description": "Публикация каждый день в 9:00",
        "cron": "0 9 * * *",
        "timezone": "Europe/Moscow"
    },
    "daily_evening": {
        "name": "Ежедневно вечером",
        "description": "Публикация каждый день в 20:00",
        "cron": "0 20 * * *",
        "timezone": "Europe/Moscow"
    },
    "weekly_monday": {
        "name": "Еженедельно в понедельник",
        "description": "Публикация каждый понедельник в 10:00",
        "cron": "0 10 * * 1",
        "timezone": "Europe/Moscow"
    },
    "weekly_friday": {
        "name": "Еженедельно в пятницу",
        "description": "Публикация каждую пятницу в 18:00",
        "cron": "0 18 * * 5",
        "timezone": "Europe/Moscow"
    },
    "monthly": {
        "name": "Ежемесячно",
        "description": "Публикация 1 числа каждого месяца в 12:00",
        "cron": "0 12 1 * *",
        "timezone": "Europe/Moscow"
    }
}
