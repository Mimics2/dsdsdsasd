"""
KOLESTECH MAIN SERVER
Основной FastAPI сервер для AI автоматизации контента
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import asyncio
import json
import logging
from contextlib import asynccontextmanager

# FastAPI импорты
from fastapi import FastAPI, HTTPException, Depends, status, WebSocket, WebSocketDisconnect, Request, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse, HTMLResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.templating import Jinja2Templates
import uvicorn

# Наши модули
sys.path.append(str(Path(__file__).parent))
from database import Database, get_db
from auth import AuthService, get_current_user, User, get_current_admin_user
from youtube_dl import YouTubeDownloader
from ai_copilot import AICopilot
from scheduler import Scheduler
from payment_monitor import PaymentMonitor
from config import settings

# Настройка логирования
logging.basicConfig(
    level=settings.LOG_LEVEL,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(settings.LOG_FILE),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Глобальные сервисы
youtube_downloader = None
ai_copilot = None
scheduler = None
payment_monitor = None
db_instance = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управление жизненным циклом приложения"""
    # Старт
    logger.info("🚀 Запуск KolesTech сервера...")
    logger.info(f"Версия: {settings.APP_VERSION}")
    logger.info(f"Режим отладки: {settings.DEBUG}")
    
    # Инициализация базы данных
    global db_instance
    db_instance = Database()
    await db_instance.init_db()
    
    # Инициализация сервисов
    global youtube_downloader, ai_copilot, scheduler, payment_monitor
    
    try:
        youtube_downloader = YouTubeDownloader()
        logger.info("✅ YouTube Downloader инициализирован")
    except Exception as e:
        logger.error(f"❌ Ошибка инициализации YouTube Downloader: {e}")
        youtube_downloader = None
    
    try:
        ai_copilot = AICopilot()
        logger.info("✅ AI Copilot инициализирован")
    except Exception as e:
        logger.error(f"❌ Ошибка инициализации AI Copilot: {e}")
        ai_copilot = None
    
    try:
        scheduler = Scheduler()
        await scheduler.initialize(db_instance)
        logger.info("✅ Scheduler инициализирован")
    except Exception as e:
        logger.error(f"❌ Ошибка инициализации Scheduler: {e}")
        scheduler = None
    
    try:
        payment_monitor = PaymentMonitor()
        await payment_monitor.initialize(db_instance)
        logger.info("✅ Payment Monitor инициализирован")
    except Exception as e:
        logger.error(f"❌ Ошибка инициализации Payment Monitor: {e}")
        payment_monitor = None
    
    # Запуск фоновых задач
    asyncio.create_task(background_tasks())
    
    yield  # Приложение работает
    
    # Остановка
    logger.info("🛑 Остановка KolesTech сервера...")
    
    if youtube_downloader:
        await youtube_downloader.close()
    
    if ai_copilot:
        await ai_copilot.close()
    
    if scheduler:
        await scheduler.close()
    
    if payment_monitor:
        await payment_monitor.close()
    
    if db_instance:
        await db_instance.close()

async def background_tasks():
    """Фоновые задачи"""
    while True:
        try:
            # Проверяем истекшие подписки
            if payment_monitor:
                expired_count = await payment_monitor.check_expired_subscriptions()
                if expired_count > 0:
                    logger.info(f"Обработано {expired_count} истекших подписок")
            
            # Очищаем старые файлы
            if youtube_downloader:
                await youtube_downloader.cleanup_old_files(days=7)
            
            await asyncio.sleep(3600)  # Каждый час
        
        except Exception as e:
            logger.error(f"Ошибка в фоновых задачах: {e}")
            await asyncio.sleep(300)

# Создание FastAPI приложения
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI автоматизация контента для Telegram, YouTube и социальных сетей",
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url="/api/redoc" if settings.DEBUG else None,
    lifespan=lifespan
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "koles-tech.ru", "www.koles-tech.ru"]
)

# Монтирование статических файлов
app.mount("/assets", StaticFiles(directory="assets"), name="assets")

# Для корня отдаем index.html
@app.get("/")
async def read_root():
    return FileResponse("index.html")

# Для HTML страниц
@app.get("/html_pages/{page_name}")
async def serve_page(page_name: str):
    page_path = f"html_pages/{page_name}.html"
    if os.path.exists(page_path):
        return FileResponse(page_path)
    raise HTTPException(status_code=404, detail="Страница не найдена")

# ===== API ENDPOINTS =====

# Аутентификация
security = HTTPBearer()

@app.post("/api/v1/auth/register")
async def register_user(
    email: str,
    password: str,
    name: str,
    telegram: str = None,
    background_tasks: BackgroundTasks = None,
    db: Database = Depends(get_db)
):
    """Регистрация нового пользователя"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.register(
            email=email,
            password=password,
            name=name,
            telegram=telegram,
            background_tasks=background_tasks
        )
        
        return JSONResponse(content=result)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка регистрации: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

@app.post("/api/v1/auth/login")
async def login_user(
    email: str,
    password: str,
    db: Database = Depends(get_db)
):
    """Вход пользователя"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.login(email, password)
        
        return JSONResponse(content=result)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка входа: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

@app.post("/api/v1/auth/refresh")
async def refresh_token(
    refresh_token: str,
    db: Database = Depends(get_db)
):
    """Обновить access токен"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.refresh_token(refresh_token)
        
        return JSONResponse(content=result)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка обновления токена: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

@app.get("/api/v1/auth/verify/{token}")
async def verify_email(token: str, db: Database = Depends(get_db)):
    """Подтверждение email"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.verify_email(token)
        
        # Перенаправляем на страницу успеха
        return HTMLResponse(content=f"""
        <html>
            <body style="font-family: Arial, sans-serif; text-align: center; padding: 50px;">
                <h1 style="color: #00ff88;">✅ Email подтвержден!</h1>
                <p>Ваш email успешно подтвержден. Теперь вы можете использовать все возможности KolesTech.</p>
                <a href="/" style="display: inline-block; background: #00f3ff; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px; margin-top: 20px;">
                    Перейти в KolesTech
                </a>
            </body>
        </html>
        """)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка подтверждения email: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

@app.post("/api/v1/auth/resend-verification")
async def resend_verification_email(
    email: str,
    background_tasks: BackgroundTasks = None,
    db: Database = Depends(get_db)
):
    """Повторно отправить email для подтверждения"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.resend_verification_email(email, background_tasks)
        
        return JSONResponse(content=result)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка повторной отправки email: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

@app.post("/api/v1/auth/request-password-reset")
async def request_password_reset(
    email: str,
    background_tasks: BackgroundTasks = None,
    db: Database = Depends(get_db)
):
    """Запросить сброс пароля"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.request_password_reset(email, background_tasks)
        
        return JSONResponse(content=result)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка запроса сброса пароля: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

@app.post("/api/v1/auth/reset-password")
async def reset_password(
    token: str,
    new_password: str,
    db: Database = Depends(get_db)
):
    """Сбросить пароль"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.reset_password(token, new_password)
        
        return JSONResponse(content=result)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка сброса пароля: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

# Профиль пользователя
@app.get("/api/v1/user/profile")
async def get_profile(user: User = Depends(get_current_user)):
    """Получить профиль пользователя"""
    return {
        "success": True,
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "telegram": user.telegram,
            "plan": user.plan,
            "timezone": user.timezone,
            "language": user.language,
            "email_verified": user.email_verified,
            "posts_count": user.posts_count,
            "downloads_count": user.downloads_count,
            "ai_requests_today": user.ai_requests_today,
            "ai_requests_total": user.ai_requests_total,
            "is_active": user.is_active,
            "created_at": user.created_at,
            "updated_at": user.updated_at,
            "last_login": user.last_login
        }
    }

@app.put("/api/v1/user/profile")
async def update_profile(
    name: Optional[str] = None,
    telegram: Optional[str] = None,
    timezone: Optional[str] = None,
    language: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Обновить профиль пользователя"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.update_profile(
            user_id=user.id,
            name=name,
            telegram=telegram,
            timezone=timezone,
            language=language
        )
        
        return JSONResponse(content=result)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка обновления профиля: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

@app.post("/api/v1/user/change-password")
async def change_password(
    current_password: str,
    new_password: str,
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Изменить пароль"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.change_password(
            user_id=user.id,
            current_password=current_password,
            new_password=new_password
        )
        
        return JSONResponse(content=result)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка изменения пароля: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

@app.delete("/api/v1/user/account")
async def delete_account(
    password: str,
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Удалить аккаунт"""
    try:
        auth_service = AuthService(db)
        result = await auth_service.delete_account(user.id, password)
        
        return JSONResponse(content=result)
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка удаления аккаунта: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Внутренняя ошибка сервера"
        )

# YouTube загрузчик
@app.post("/api/v1/tools/download")
async def download_video(
    url: str,
    format: str = "mp4",
    quality: str = "720",
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Скачать видео с YouTube"""
    if not youtube_downloader:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="YouTube загрузчик временно недоступен"
        )
    
    try:
        # Проверяем лимиты пользователя
        if user.plan == "free" and int(quality) >= 1440:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Качество 2K+ доступно только для Pro тарифа"
            )
        
        # Проверяем дневной лимит
        downloads_today = await db.get_user_downloads_today(user.id)
        max_downloads = settings.PLANS[user.plan]["download_size_limit"] / 100
        
        if len(downloads_today) >= max_downloads:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Достигнут дневной лимит загрузок"
            )
        
        # Загружаем видео
        result = await youtube_downloader.download(
            url=url,
            format=format,
            quality=quality,
            user_id=user.id
        )
        
        # Сохраняем в историю
        await db.add_download_history(
            user_id=user.id,
            url=url,
            format=format,
            quality=quality,
            file_size=result["size"],
            file_path=result["path"]
        )
        
        return {
            "success": True,
            "message": "Видео успешно скачано",
            "data": result
        }
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка загрузки видео: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ошибка загрузки видео: {str(e)}"
        )

@app.get("/api/v1/tools/downloads")
async def get_download_history(
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Получить историю загрузок"""
    try:
        downloads = await db.get_download_history(user.id, limit)
        
        return {
            "success": True,
            "data": [
                {
                    "id": d.id,
                    "url": d.url,
                    "format": d.format,
                    "quality": d.quality,
                    "file_size": d.file_size,
                    "status": d.status,
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                    "completed_at": d.completed_at.isoformat() if d.completed_at else None
                }
                for d in downloads
            ]
        }
    except Exception as e:
        logger.error(f"Ошибка получения истории загрузок: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/v1/tools/video-info")
async def get_video_info(
    url: str,
    user: User = Depends(get_current_user)
):
    """Получить информацию о видео"""
    if not youtube_downloader:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="YouTube загрузчик временно недоступен"
        )
    
    try:
        info = await youtube_downloader.get_video_info(url)
        return {
            "success": True,
            "data": info
        }
    except Exception as e:
        logger.error(f"Ошибка получения информации о видео: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# AI Копирайтер
@app.post("/api/v1/ai/generate")
async def generate_content(
    prompt: str,
    tone: str = "casual",
    length: str = "medium",
    language: str = "ru",
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Сгенерировать контент с помощью AI"""
    if not ai_copilot:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI сервис временно недоступен"
        )
    
    try:
        # Проверяем лимиты AI запросов
        ai_requests_today = await db.get_ai_requests_today(user.id)
        max_requests = settings.PLANS[user.plan]["ai_requests_per_day"]
        
        if len(ai_requests_today) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Достигнут дневной лимит AI запросов ({max_requests})"
            )
        
        # Генерируем контент
        result = await ai_copilot.generate(
            prompt=prompt,
            tone=tone,
            length=length,
            language=language,
            user_id=user.id
        )
        
        # Сохраняем в историю
        await db.add_ai_history(
            user_id=user.id,
            prompt=prompt,
            response=result["text"],
            tone=tone,
            length=length,
            language=language,
            tokens_used=result["tokens"]
        )
        
        return {
            "success": True,
            "data": result
        }
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка генерации AI: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ошибка генерации: {str(e)}"
        )

@app.post("/api/v1/ai/generate-batch")
async def generate_batch_content(
    prompts: List[str],
    tone: str = "casual",
    length: str = "medium",
    language: str = "ru",
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Сгенерировать несколько текстов за один запрос"""
    if not ai_copilot:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI сервис временно недоступен"
        )
    
    try:
        # Проверяем лимиты
        ai_requests_today = await db.get_ai_requests_today(user.id)
        max_requests = settings.PLANS[user.plan]["ai_requests_per_day"]
        
        if len(ai_requests_today) + len(prompts) > max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Превышен дневной лимит AI запросов"
            )
        
        # Генерируем контент
        results = await ai_copilot.generate_batch(
            prompts=prompts,
            tone=tone,
            length=length,
            language=language,
            user_id=user.id
        )
        
        # Сохраняем в историю
        for i, result in enumerate(results):
            await db.add_ai_history(
                user_id=user.id,
                prompt=prompts[i],
                response=result["text"],
                tone=tone,
                length=length,
                language=language,
                tokens_used=result["tokens"]
            )
        
        return {
            "success": True,
            "data": results
        }
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Ошибка пакетной генерации AI: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ошибка генерации: {str(e)}"
        )

@app.get("/api/v1/ai/history")
async def get_ai_history(
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Получить историю AI запросов"""
    try:
        history = await db.get_ai_history(user.id, limit)
        
        return {
            "success": True,
            "data": [
                {
                    "id": h.id,
                    "prompt": h.prompt[:100] + "..." if len(h.prompt) > 100 else h.prompt,
                    "response": h.response[:200] + "..." if len(h.response) > 200 else h.response,
                    "tone": h.tone,
                    "length": h.length,
                    "language": h.language,
                    "model": h.model,
                    "tokens_used": h.tokens_used,
                    "created_at": h.created_at.isoformat() if h.created_at else None
                }
                for h in history
            ]
        }
    except Exception as e:
        logger.error(f"Ошибка получения истории AI: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Планировщик
@app.post("/api/v1/scheduler/post")
async def schedule_post(
    channel_id: int,
    content: str,
    schedule_time: str,
    media_urls: List[str] = None,
    hashtags: List[str] = None,
    timezone: str = "Europe/Moscow",
    user: User = Depends(get_current_user)
):
    """Запланировать пост"""
    if not scheduler:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Планировщик временно недоступен"
        )
    
    try:
        # Парсим время
        from datetime import datetime
        schedule_datetime = datetime.fromisoformat(schedule_time.replace('Z', '+00:00'))
        
        # Проверяем лимиты
        user_channels = await db_instance.get_user_channels(user.id)
        max_channels = settings.PLANS[user.plan]["channels"]
        
        if max_channels > 0 and len(user_channels) >= max_channels:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Достигнут лимит каналов ({max_channels})"
            )
        
        # Проверяем, принадлежит ли канал пользователю
        if channel_id not in [c.id for c in user_channels]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Канал не найден или не принадлежит вам"
            )
        
        # Создаем пост
        result = await scheduler.schedule_post(
            user_id=user.id,
            channel_id=channel_id,
            content=content,
            schedule_time=schedule_datetime,
            media_urls=media_urls or [],
            hashtags=hashtags or [],
            timezone=timezone
        )
        
        return {
            "success": True,
            "message": "Пост запланирован",
            "data": result
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Ошибка планирования поста: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/v1/scheduler/posts")
async def get_scheduled_posts(
    status_filter: Optional[str] = None,
    limit: int = 100,
    user: User = Depends(get_current_user)
):
    """Получить запланированные посты"""
    if not scheduler:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Планировщик временно недоступен"
        )
    
    try:
        posts = await scheduler.get_scheduled_posts(user.id, status_filter, limit)
        return {
            "success": True,
            "data": posts
        }
    except Exception as e:
        logger.error(f"Ошибка получения постов: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.delete("/api/v1/scheduler/posts/{post_id}")
async def cancel_post(
    post_id: int,
    user: User = Depends(get_current_user)
):
    """Отменить запланированный пост"""
    if not scheduler:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Планировщик временно недоступен"
        )
    
    try:
        success = await scheduler.cancel_post(user.id, post_id)
        return {
            "success": success,
            "message": "Пост отменен" if success else "Не удалось отменить пост"
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Ошибка отмены поста: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Telegram каналы
@app.post("/api/v1/channels/connect")
async def connect_channel(
    channel_username: str,
    api_id: str,
    api_hash: str,
    session_string: Optional[str] = None,
    user: User = Depends(get_current_user)
):
    """Подключить Telegram канал"""
    if not scheduler:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Планировщик временно недоступен"
        )
    
    try:
        result = await scheduler.connect_channel(
            user_id=user.id,
            channel_username=channel_username,
            api_id=api_id,
            api_hash=api_hash,
            session_string=session_string
        )
        
        return {
            "success": True,
            "message": "Канал подключен",
            "data": result
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Ошибка подключения канала: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/v1/channels")
async def get_channels(
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Получить каналы пользователя"""
    try:
        channels = await db.get_user_channels(user.id)
        
        return {
            "success": True,
            "data": [
                {
                    "id": c.id,
                    "username": c.username,
                    "title": c.title,
                    "channel_id": c.channel_id,
                    "subscribers_count": c.subscribers_count,
                    "is_active": c.is_active,
                    "is_connected": c.is_connected,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None
                }
                for c in channels
            ]
        }
    except Exception as e:
        logger.error(f"Ошибка получения каналов: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Платежи
@app.get("/api/v1/payment/plans")
async def get_plans():
    """Получить список тарифов"""
    return {
        "success": True,
        "data": settings.PLANS
    }

@app.get("/api/v1/payment/subscription")
async def get_subscription(
    user: User = Depends(get_current_user)
):
    """Получить информацию о подписке пользователя"""
    if not payment_monitor:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Платежная система временно недоступна"
        )
    
    try:
        subscription = await payment_monitor.get_user_subscription(user.id)
        return {
            "success": True,
            "data": subscription
        }
    except Exception as e:
        logger.error(f"Ошибка получения подписки: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/api/v1/payment/subscribe")
async def subscribe_plan(
    plan_id: str,
    provider: str = None,
    user: User = Depends(get_current_user)
):
    """Подписаться на тариф"""
    if not payment_monitor:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Платежная система временно недоступна"
        )
    
    try:
        result = await payment_monitor.create_subscription(
            user_id=user.id,
            plan_id=plan_id,
            provider=provider
        )
        
        return {
            "success": True,
            "message": "Платеж создан",
            "data": result
        }
    except Exception as e:
        logger.error(f"Ошибка создания платежа: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/v1/payment/history")
async def get_payment_history(
    limit: int = 50,
    user: User = Depends(get_current_user)
):
    """Получить историю платежей"""
    if not payment_monitor:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Платежная система временно недоступна"
        )
    
    try:
        history = await payment_monitor.get_payment_history(user.id, limit)
        return {
            "success": True,
            "data": history
        }
    except Exception as e:
        logger.error(f"Ошибка получения истории платежей: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/api/v1/payment/webhook/{provider}")
async def payment_webhook(
    provider: str,
    request: Request
):
    """Webhook для платежных систем"""
    if not payment_monitor:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Платежная система временно недоступна"
        )
    
    try:
        result = await payment_monitor.process_webhook(request, provider)
        return JSONResponse(content=result)
    except Exception as e:
        logger.error(f"Ошибка обработки webhook: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Статистика
@app.get("/api/v1/stats/user")
async def get_user_stats(
    user: User = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """Получить статистику пользователя"""
    try:
        stats = await db.get_user_stats(user.id)
        stats["plan"] = user.plan
        return {
            "success": True,
            "data": stats
        }
    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/v1/stats/global")
async def get_global_stats(db: Database = Depends(get_db)):
    """Получить глобальную статистику"""
    try:
        total_users = await db.get_total_users()
        total_posts = await db.get_total_posts()
        total_downloads = await db.get_total_downloads()
        
        # Получаем активных пользователей (за последние 24 часа)
        from datetime import datetime, timedelta
        async with db.get_session() as session:
            from sqlalchemy import select, func
            from models import User
            
            yesterday = datetime.utcnow() - timedelta(hours=24)
            stmt = select(func.count(User.id)).where(User.last_login >= yesterday)
            result = await session.execute(stmt)
            active_users = result.scalar() or 0
        
        return {
            "success": True,
            "data": {
                "total_users": total_users,
                "total_posts": total_posts,
                "total_downloads": total_downloads,
                "active_users": active_users,
                "uptime": "99.9%"
            }
        }
    except Exception as e:
        logger.error(f"Ошибка получения глобальной статистики: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Админ эндпоинты
@app.get("/api/v1/admin/users")
async def admin_get_users(
    limit: int = 100,
    offset: int = 0,
    admin: User = Depends(get_current_admin_user),
    db: Database = Depends(get_db)
):
    """Получить список пользователей (админ)"""
    try:
        async with db.get_session() as session:
            from sqlalchemy import select
            from models import User
            
            stmt = select(User).order_by(User.created_at.desc()).limit(limit).offset(offset)
            result = await session.execute(stmt)
            users = result.scalars().all()
            
            return {
                "success": True,
                "data": [
                    {
                        "id": u.id,
                        "email": u.email,
                        "name": u.name,
                        "plan": u.plan,
                        "email_verified": u.email_verified,
                        "is_active": u.is_active,
                        "created_at": u.created_at.isoformat() if u.created_at else None,
                        "last_login": u.last_login.isoformat() if u.last_login else None
                    }
                    for u in users
                ]
            }
    except Exception as e:
        logger.error(f"Ошибка получения списка пользователей: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/v1/admin/stats")
async def admin_get_stats(
    admin: User = Depends(get_current_admin_user)
):
    """Получить административную статистику"""
    try:
        # Статистика платежей
        revenue_stats = {}
        if payment_monitor:
            revenue_stats = await payment_monitor.get_revenue_stats()
        
        # Статистика планировщика
        scheduler_stats = {}
        if scheduler:
            scheduler_stats = await scheduler.get_scheduler_stats()
        
        # Статистика AI
        ai_stats = {}
        if ai_copilot:
            ai_stats = ai_copilot.get_usage_stats()
        
        return {
            "success": True,
            "data": {
                "revenue": revenue_stats,
                "scheduler": scheduler_stats,
                "ai": ai_stats
            }
        }
    except Exception as e:
        logger.error(f"Ошибка получения административной статистики: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# WebSocket для реального времени
@app.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: int):
    """WebSocket для обновлений в реальном времени"""
    await websocket.accept()
    
    try:
        # Проверяем аутентификацию
        data = await websocket.receive_json()
        token = data.get("token")
        
        if not token:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        # Проверяем токен
        try:
            from auth import AuthService
            auth_service = AuthService(db_instance)
            payload = auth_service.verify_token(token)
            
            if payload.get("user_id") != user_id:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return
                
        except Exception:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        while True:
            try:
                # Ждем команду от клиента
                data = await websocket.receive_json()
                command = data.get("command")
                
                if command == "get_stats":
                    # Отправляем статистику
                    stats = await db_instance.get_user_stats(user_id)
                    await websocket.send_json({
                        "type": "stats_update",
                        "data": stats
                    })
                
                elif command == "subscribe":
                    # Подписка на обновления
                    channel = data.get("channel")
                    if channel == "notifications":
                        # Отправляем уведомления
                        await websocket.send_json({
                            "type": "notification",
                            "data": {
                                "title": "Обновление",
                                "message": "Вы подключены к WebSocket",
                                "timestamp": datetime.now().isoformat()
                            }
                        })
                
                await asyncio.sleep(1)
                
            except WebSocketDisconnect:
                logger.info(f"WebSocket отключен для пользователя {user_id}")
                break
            except Exception as e:
                logger.error(f"Ошибка WebSocket: {e}")
                await websocket.send_json({
                    "type": "error",
                    "data": {"message": str(e)}
                })
                
    except Exception as e:
        logger.error(f"Ошибка WebSocket подключения: {e}")
        await websocket.close()

# Health check
@app.get("/api/health")
async def health_check():
    """Проверка здоровья сервера"""
    
    services = {
        "database": False,
        "youtube_downloader": youtube_downloader is not None,
        "ai_copilot": ai_copilot is not None,
        "scheduler": scheduler is not None,
        "payment_monitor": payment_monitor is not None
    }
    
    # Проверяем базу данных
    if db_instance:
        try:
            async with db_instance.get_session() as session:
                from sqlalchemy import text
                await session.execute(text("SELECT 1"))
                services["database"] = True
        except Exception as e:
            logger.error(f"Ошибка проверки БД: {e}")
    
    all_healthy = all(services.values())
    
    return {
        "status": "healthy" if all_healthy else "degraded",
        "timestamp": datetime.now().isoformat(),
        "version": settings.APP_VERSION,
        "services": services
    }

# Обработка ошибок
@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": exc.detail,
            "code": exc.status_code
        }
    )

@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    logger.error(f"Необработанная ошибка: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": "Внутренняя ошибка сервера",
            "code": 500
        }
    )

if __name__ == "__main__":
    # Запуск сервера
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info"
    )
