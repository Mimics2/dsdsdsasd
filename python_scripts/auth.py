"""
KOLESTECH AUTHENTICATION
Модуль для аутентификации и авторизации
"""

import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Tuple
import hashlib
import hmac
import jwt
from jwt.exceptions import InvalidTokenError

from fastapi import HTTPException, status, Depends, BackgroundTasks
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from passlib.context import CryptContext
import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import re

from config import settings
from models import User, UserCreate, UserResponse, Token, TokenData
from database import Database, get_db

# Контекст для хэширования паролей
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT настройки
ALGORITHM = settings.JWT_ALGORITHM
SECRET_KEY = settings.SECRET_KEY
ACCESS_TOKEN_EXPIRE_MINUTES = settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES

security = HTTPBearer()


class AuthService:
    """Сервис аутентификации"""
    
    def __init__(self, db: Database):
        self.db = db
    
    # ===== ВАЛИДАЦИЯ =====
    def _validate_email(self, email: str) -> bool:
        """Проверить валидность email"""
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return re.match(pattern, email) is not None
    
    def _validate_password(self, password: str) -> Tuple[bool, str]:
        """Проверить надежность пароля"""
        if len(password) < 8:
            return False, "Пароль должен содержать минимум 8 символов"
        if not re.search(r'[A-Z]', password):
            return False, "Пароль должен содержать хотя бы одну заглавную букву"
        if not re.search(r'[a-z]', password):
            return False, "Пароль должен содержать хотя бы одну строчную букву"
        if not re.search(r'\d', password):
            return False, "Пароль должен содержать хотя бы одну цифру"
        return True, ""
    
    def _validate_telegram(self, telegram: str) -> bool:
        """Проверить валидность Telegram username"""
        if not telegram:
            return True
        pattern = r'^@[a-zA-Z0-9_]{5,32}$'
        return re.match(pattern, telegram) is not None
    
    # ===== ХЭШИРОВАНИЕ ПАРОЛЕЙ =====
    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Проверить пароль"""
        return pwd_context.verify(plain_password, hashed_password)
    
    def get_password_hash(self, password: str) -> str:
        """Получить хэш пароля"""
        return pwd_context.hash(password)
    
    # ===== JWT ТОКЕНЫ =====
    def create_access_token(self, data: Dict, expires_delta: Optional[timedelta] = None) -> str:
        """Создать JWT токен"""
        to_encode = data.copy()
        
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        
        to_encode.update({
            "exp": expire,
            "iat": datetime.utcnow(),
            "type": "access"
        })
        
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
        return encoded_jwt
    
    def create_refresh_token(self, user_id: int) -> str:
        """Создать refresh токен"""
        payload = {
            "user_id": user_id,
            "type": "refresh",
            "exp": datetime.utcnow() + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
        }
        return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    
    def verify_token(self, token: str) -> Dict:
        """Верифицировать JWT токен"""
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            return payload
        except InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Недействительный токен",
                headers={"WWW-Authenticate": "Bearer"}
            )
    
    # ===== РЕГИСТРАЦИЯ И ВХОД =====
    async def register(
        self,
        email: str,
        password: str,
        name: str,
        telegram: Optional[str] = None,
        background_tasks: BackgroundTasks = None
    ) -> Dict[str, Any]:
        """Зарегистрировать нового пользователя"""
        
        # Валидация
        if not self._validate_email(email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Некорректный email адрес"
            )
        
        is_valid, error_msg = self._validate_password(password)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error_msg
            )
        
        if not self._validate_telegram(telegram):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Некорректный Telegram username (формат: @username)"
            )
        
        if len(name) < 2 or len(name) > 50:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Имя должно содержать от 2 до 50 символов"
            )
        
        # Проверяем, существует ли пользователь
        existing_user = await self.db.get_user_by_email(email)
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Пользователь с таким email уже существует"
            )
        
        # Создаем пользователя
        user_data = {
            "email": email.lower(),
            "name": name.strip(),
            "telegram": telegram.strip() if telegram else None,
            "password_hash": self.get_password_hash(password),
            "plan": "free",
            "settings": {
                "theme": "dark",
                "notifications": True,
                "timezone": settings.DEFAULT_TIMEZONE,
                "language": settings.DEFAULT_LANGUAGE
            }
        }
        
        user = await self.db.create_user(user_data)
        
        # Создаем email токен
        verification_token = self.create_verification_token(user.id)
        
        # Отправляем email в фоне если есть background_tasks
        if background_tasks:
            background_tasks.add_task(
                self.send_verification_email,
                user,
                verification_token
            )
        else:
            # В синхронном режиме
            await self.send_verification_email(user, verification_token)
        
        # Создаем токены
        token_data = TokenData(
            user_id=user.id,
            email=user.email,
            plan=user.plan,
            is_admin=user.is_admin
        ).dict()
        
        access_token = self.create_access_token(token_data)
        refresh_token = self.create_refresh_token(user.id)
        
        return {
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "telegram": user.telegram,
                "plan": user.plan,
                "email_verified": user.email_verified,
                "created_at": user.created_at
            },
            "tokens": {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
            }
        }
    
    async def login(self, email: str, password: str) -> Dict[str, Any]:
        """Войти в систему"""
        
        # Получаем пользователя
        user = await self.db.get_user_by_email(email.lower())
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Неверные учетные данные"
            )
        
        # Проверяем пароль
        if not self.verify_password(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Неверные учетные данные"
            )
        
        # Проверяем, активен ли пользователь
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Аккаунт заблокирован"
            )
        
        # Обновляем время последнего входа
        await self.db.update_user(user.id, {"last_login": datetime.utcnow()})
        
        # Создаем токены
        token_data = TokenData(
            user_id=user.id,
            email=user.email,
            plan=user.plan,
            is_admin=user.is_admin
        ).dict()
        
        access_token = self.create_access_token(token_data)
        refresh_token = self.create_refresh_token(user.id)
        
        return {
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "telegram": user.telegram,
                "plan": user.plan,
                "email_verified": user.email_verified,
                "created_at": user.created_at,
                "last_login": user.last_login
            },
            "tokens": {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
            }
        }
    
    async def refresh_token(self, refresh_token: str) -> Dict[str, Any]:
        """Обновить access токен"""
        
        try:
            payload = self.verify_token(refresh_token)
            
            if payload.get("type") != "refresh":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Неверный тип токена"
                )
            
            user_id = payload.get("user_id")
            if not user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Неверный токен"
                )
            
            user = await self.db.get_user(user_id)
            if not user or not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Пользователь не найден или не активен"
                )
            
            # Создаем новый access токен
            token_data = TokenData(
                user_id=user.id,
                email=user.email,
                plan=user.plan,
                is_admin=user.is_admin
            ).dict()
            
            access_token = self.create_access_token(token_data)
            
            return {
                "access_token": access_token,
                "token_type": "bearer",
                "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
            }
            
        except InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Недействительный токен"
            )
    
    # ===== ПОДТВЕРЖДЕНИЕ EMAIL =====
    def create_verification_token(self, user_id: int) -> str:
        """Создать токен для подтверждения email"""
        payload = {
            "user_id": user_id,
            "type": "email_verification",
            "exp": datetime.utcnow() + timedelta(days=7)
        }
        return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    
    def verify_verification_token(self, token: str) -> int:
        """Проверить токен подтверждения email"""
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            if payload.get("type") != "email_verification":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Неверный тип токена"
                )
            return payload["user_id"]
        except InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Недействительный или просроченный токен"
            )
    
    async def send_verification_email(self, user: User, token: str):
        """Отправить email для подтверждения"""
        
        if not settings.SMTP_HOST or not settings.SMTP_USER:
            logger.warning("SMTP не настроен, email не будет отправлен")
            return
        
        verification_url = f"{settings.EMAIL_VERIFICATION_URL}{token}"
        
        # Создаем email
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "Подтверждение email - KolesTech"
        msg["From"] = settings.EMAIL_FROM
        msg["To"] = user.email
        
        # HTML версия
        html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto;">
            <div style="background: linear-gradient(135deg, #0a0a0f 0%, #1a1a2e 100%); padding: 30px; border-radius: 10px;">
                <div style="text-align: center; margin-bottom: 30px;">
                    <h1 style="color: #00f3ff; margin: 0;">KolesTech</h1>
                    <p style="color: #b0b0ff; margin: 5px 0 0 0;">AI автоматизация контента</p>
                </div>
                
                <div style="background: rgba(255, 255, 255, 0.05); padding: 25px; border-radius: 8px; border: 1px solid rgba(0, 243, 255, 0.2);">
                    <h2 style="color: #ffffff; margin-top: 0;">Подтверждение email</h2>
                    <p style="color: #b0b0ff;">Здравствуйте, <strong>{user.name}</strong>!</p>
                    <p style="color: #b0b0ff;">Спасибо за регистрацию в KolesTech. Для завершения регистрации подтвердите ваш email адрес:</p>
                    
                    <div style="text-align: center; margin: 30px 0;">
                        <a href="{verification_url}" style="display: inline-block; background: linear-gradient(135deg, #00f3ff, #9d00ff); color: white; padding: 12px 30px; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 16px;">
                            Подтвердить email
                        </a>
                    </div>
                    
                    <p style="color: #8888cc; font-size: 14px;">
                        Или скопируйте ссылку:<br>
                        <code style="background: rgba(0, 0, 0, 0.3); padding: 5px 10px; border-radius: 3px; word-break: break-all;">
                            {verification_url}
                        </code>
                    </p>
                    
                    <p style="color: #8888cc; font-size: 14px; margin-top: 30px;">
                        Если вы не регистрировались в KolesTech, проигнорируйте это письмо.
                    </p>
                    
                    <p style="color: #8888cc; font-size: 14px; margin-top: 20px;">
                        Ссылка действительна в течение 7 дней.
                    </p>
                </div>
                
                <div style="text-align: center; margin-top: 30px; padding-top: 20px; border-top: 1px solid rgba(255, 255, 255, 0.1);">
                    <p style="color: #8888cc; font-size: 12px;">
                        © 2026 KolesTech. Все права защищены.<br>
                        Домен: koles-tech.ru
                    </p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # Текстовая версия
        text = f"""
        Подтверждение email - KolesTech
        
        Здравствуйте, {user.name}!
        
        Спасибо за регистрацию в KolesTech. Для завершения регистрации подтвердите ваш email адрес:
        
        {verification_url}
        
        Ссылка действительна в течение 7 дней.
        
        Если вы не регистрировались в KolesTech, проигнорируйте это письмо.
        
        © 2026 KolesTech. Все права защищены.
        Домен: koles-tech.ru
        """
        
        part1 = MIMEText(text, "plain")
        part2 = MIMEText(html, "html")
        
        msg.attach(part1)
        msg.attach(part2)
        
        # Отправляем email
        try:
            await aiosmtplib.send(
                msg,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                username=settings.SMTP_USER,
                password=settings.SMTP_PASSWORD,
                start_tls=True,
                timeout=10
            )
            logger.info(f"Email отправлен на {user.email}")
        except Exception as e:
            logger.error(f"Ошибка отправки email: {e}")
    
    async def verify_email(self, token: str) -> Dict[str, Any]:
        """Подтвердить email пользователя"""
        
        user_id = self.verify_verification_token(token)
        
        try:
            await self.db.verify_user_email(user_id)
            
            # Получаем пользователя
            user = await self.db.get_user(user_id)
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Пользователь не найден"
                )
            
            return {
                "success": True,
                "message": "Email успешно подтвержден",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name,
                    "email_verified": user.email_verified
                }
            }
            
        except Exception as e:
            logger.error(f"Ошибка подтверждения email: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Не удалось подтвердить email"
            )
    
    async def resend_verification_email(
        self,
        email: str,
        background_tasks: BackgroundTasks = None
    ) -> Dict[str, Any]:
        """Повторно отправить email для подтверждения"""
        
        user = await self.db.get_user_by_email(email.lower())
        if not user:
            # Для безопасности не сообщаем, что пользователь не найден
            return {
                "success": True,
                "message": "Если email зарегистрирован, письмо будет отправлено"
            }
        
        if user.email_verified:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email уже подтвержден"
            )
        
        # Создаем новый токен
        verification_token = self.create_verification_token(user.id)
        
        # Отправляем email
        if background_tasks:
            background_tasks.add_task(
                self.send_verification_email,
                user,
                verification_token
            )
        else:
            await self.send_verification_email(user, verification_token)
        
        return {
            "success": True,
            "message": "Письмо с подтверждением отправлено"
        }
    
    # ===== СБРОС ПАРОЛЯ =====
    def create_password_reset_token(self, user_id: int) -> str:
        """Создать токен для сброса пароля"""
        payload = {
            "user_id": user_id,
            "type": "password_reset",
            "exp": datetime.utcnow() + timedelta(hours=2)
        }
        return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    
    def verify_password_reset_token(self, token: str) -> int:
        """Проверить токен сброса пароля"""
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            if payload.get("type") != "password_reset":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Неверный тип токена"
                )
            return payload["user_id"]
        except InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Недействительный или просроченный токен"
            )
    
    async def request_password_reset(
        self,
        email: str,
        background_tasks: BackgroundTasks = None
    ) -> Dict[str, Any]:
        """Запросить сброс пароля"""
        
        user = await self.db.get_user_by_email(email.lower())
        if not user:
            # Для безопасности не сообщаем, что пользователь не найден
            return {
                "success": True,
                "message": "Если email зарегистрирован, письмо будет отправлено"
            }
        
        # Создаем токен сброса
        reset_token = self.create_password_reset_token(user.id)
        reset_url = f"{settings.EMAIL_VERIFICATION_URL}reset/{reset_token}"
        
        # Создаем email
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "Сброс пароля - KolesTech"
        msg["From"] = settings.EMAIL_FROM
        msg["To"] = user.email
        
        # HTML версия
        html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto;">
            <div style="background: linear-gradient(135deg, #0a0a0f 0%, #1a1a2e 100%); padding: 30px; border-radius: 10px;">
                <div style="text-align: center; margin-bottom: 30px;">
                    <h1 style="color: #00f3ff; margin: 0;">KolesTech</h1>
                    <p style="color: #b0b0ff; margin: 5px 0 0 0;">AI автоматизация контента</p>
                </div>
                
                <div style="background: rgba(255, 255, 255, 0.05); padding: 25px; border-radius: 8px; border: 1px solid rgba(0, 243, 255, 0.2);">
                    <h2 style="color: #ffffff; margin-top: 0;">Сброс пароля</h2>
                    <p style="color: #b0b0ff;">Здравствуйте, <strong>{user.name}</strong>!</p>
                    <p style="color: #b0b0ff;">Вы запросили сброс пароля для вашего аккаунта KolesTech.</p>
                    
                    <div style="text-align: center; margin: 30px 0;">
                        <a href="{reset_url}" style="display: inline-block; background: linear-gradient(135deg, #ff0080, #ff5500); color: white; padding: 12px 30px; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 16px;">
                            Сбросить пароль
                        </a>
                    </div>
                    
                    <p style="color: #8888cc; font-size: 14px;">
                        Или скопируйте ссылку:<br>
                        <code style="background: rgba(0, 0, 0, 0.3); padding: 5px 10px; border-radius: 3px; word-break: break-all;">
                            {reset_url}
                        </code>
                    </p>
                    
                    <p style="color: #8888cc; font-size: 14px; margin-top: 30px;">
                        Если вы не запрашивали сброс пароля, проигнорируйте это письмо.
                    </p>
                    
                    <p style="color: #8888cc; font-size: 14px; margin-top: 20px;">
                        Ссылка действительна в течение 2 часов.
                    </p>
                </div>
                
                <div style="text-align: center; margin-top: 30px; padding-top: 20px; border-top: 1px solid rgba(255, 255, 255, 0.1);">
                    <p style="color: #8888cc; font-size: 12px;">
                        © 2026 KolesTech. Все права защищены.<br>
                        Домен: koles-tech.ru
                    </p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # Текстовая версия
        text = f"""
        Сброс пароля - KolesTech
        
        Здравствуйте, {user.name}!
        
        Вы запросили сброс пароля для вашего аккаунта KolesTech.
        
        {reset_url}
        
        Ссылка действительна в течение 2 часов.
        
        Если вы не запрашивали сброс пароля, проигнорируйте это письмо.
        
        © 2026 KolesTech. Все права защищены.
        Домен: koles-tech.ru
        """
        
        part1 = MIMEText(text, "plain")
        part2 = MIMEText(html, "html")
        
        msg.attach(part1)
        msg.attach(part2)
        
        # Отправляем email
        if background_tasks:
            background_tasks.add_task(
                self._send_email,
                msg
            )
        else:
            await self._send_email(msg)
        
        return {
            "success": True,
            "message": "Письмо со сбросом пароля отправлено"
        }
    
    async def _send_email(self, msg: MIMEMultipart):
        """Отправить email"""
        try:
            await aiosmtplib.send(
                msg,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                username=settings.SMTP_USER,
                password=settings.SMTP_PASSWORD,
                start_tls=True,
                timeout=10
            )
        except Exception as e:
            logger.error(f"Ошибка отправки email: {e}")
    
    async def reset_password(self, token: str, new_password: str) -> Dict[str, Any]:
        """Сбросить пароль пользователя"""
        
        # Валидация пароля
        is_valid, error_msg = self._validate_password(new_password)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error_msg
            )
        
        user_id = self.verify_password_reset_token(token)
        
        # Обновляем пароль
        new_password_hash = self.get_password_hash(new_password)
        await self.db.update_user(user_id, {"password_hash": new_password_hash})
        
        # Получаем пользователя
        user = await self.db.get_user(user_id)
        
        return {
            "success": True,
            "message": "Пароль успешно изменен",
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name
            }
        }
    
    # ===== УПРАВЛЕНИЕ АККАУНТОМ =====
    async def update_profile(
        self,
        user_id: int,
        name: Optional[str] = None,
        telegram: Optional[str] = None,
        timezone: Optional[str] = None,
        language: Optional[str] = None
    ) -> Dict[str, Any]:
        """Обновить профиль пользователя"""
        
        updates = {}
        
        if name is not None:
            if len(name) < 2 or len(name) > 50:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Имя должно содержать от 2 до 50 символов"
                )
            updates["name"] = name.strip()
        
        if telegram is not None:
            if not self._validate_telegram(telegram):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Некорректный Telegram username (формат: @username)"
                )
            updates["telegram"] = telegram.strip()
        
        if timezone is not None:
            # Проверяем валидность таймзоны
            try:
                import pytz
                pytz.timezone(timezone)
                updates["timezone"] = timezone
            except pytz.exceptions.UnknownTimeZoneError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Некорректная таймзона"
                )
        
        if language is not None:
            if language not in ["ru", "en", "es", "de", "fr"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Неподдерживаемый язык"
                )
            updates["language"] = language
        
        if updates:
            await self.db.update_user(user_id, updates)
        
        # Получаем обновленного пользователя
        user = await self.db.get_user(user_id)
        
        return {
            "success": True,
            "message": "Профиль обновлен",
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "telegram": user.telegram,
                "plan": user.plan,
                "timezone": user.timezone,
                "language": user.language,
                "email_verified": user.email_verified,
                "created_at": user.created_at
            }
        }
    
    async def change_password(
        self,
        user_id: int,
        current_password: str,
        new_password: str
    ) -> Dict[str, Any]:
        """Изменить пароль"""
        
        # Получаем пользователя
        user = await self.db.get_user(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Пользователь не найден"
            )
        
        # Проверяем текущий пароль
        if not self.verify_password(current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Неверный текущий пароль"
            )
        
        # Валидация нового пароля
        is_valid, error_msg = self._validate_password(new_password)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error_msg
            )
        
        # Проверяем, что новый пароль не совпадает со старым
        if self.verify_password(new_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Новый пароль должен отличаться от текущего"
            )
        
        # Обновляем пароль
        new_password_hash = self.get_password_hash(new_password)
        await self.db.update_user(user_id, {"password_hash": new_password_hash})
        
        return {
            "success": True,
            "message": "Пароль успешно изменен"
        }
    
    async def delete_account(self, user_id: int, password: str) -> Dict[str, Any]:
        """Удалить аккаунт"""
        
        # Получаем пользователя
        user = await self.db.get_user(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Пользователь не найден"
            )
        
        # Проверяем пароль
        if not self.verify_password(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Неверный пароль"
            )
        
        # Удаляем пользователя
        await self.db.delete_user(user_id)
        
        return {
            "success": True,
            "message": "Аккаунт успешно удален"
        }


# ===== ЗАВИСИМОСТИ ДЛЯ FASTAPI =====

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Database = Depends(get_db)
) -> User:
    """Получить текущего пользователя из JWT токена"""
    auth_service = AuthService(db)
    
    try:
        payload = auth_service.verify_token(credentials.credentials)
        user_id = payload.get("user_id")
        
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Недействительный токен"
            )
        
        user = await db.get_user(user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Пользователь не найден"
            )
        
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Аккаунт заблокирован"
            )
        
        return user
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительный токен"
        )

async def get_current_admin_user(user: User = Depends(get_current_user)) -> User:
    """Получить текущего администратора"""
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Требуются права администратора"
        )
    return user


# ===== УТИЛИТЫ =====

def create_test_users(db: Database):
    """Создать тестовых пользователей (для разработки)"""
    test_users = [
        {
            "email": "admin@koles-tech.ru",
            "name": "Администратор",
            "telegram": "@koles_admin",
            "password_hash": pwd_context.hash("Admin123!"),
            "plan": "pro",
            "is_admin": True,
            "email_verified": True,
            "settings": {
                "theme": "dark",
                "notifications": True,
                "timezone": "Europe/Moscow",
                "language": "ru"
            }
        },
        {
            "email": "user@koles-tech.ru",
            "name": "Тестовый Пользователь",
            "telegram": "@koles_user",
            "password_hash": pwd_context.hash("User123!"),
            "plan": "standard",
            "email_verified": True,
            "settings": {
                "theme": "dark",
                "notifications": True,
                "timezone": "Europe/Moscow",
                "language": "ru"
            }
        },
        {
            "email": "free@koles-tech.ru",
            "name": "Бесплатный Пользователь",
            "telegram": "@koles_free",
            "password_hash": pwd_context.hash("Free123!"),
            "plan": "free",
            "email_verified": True,
            "settings": {
                "theme": "dark",
                "notifications": True,
                "timezone": "Europe/Moscow",
                "language": "ru"
            }
        }
    ]
    
    return test_users
