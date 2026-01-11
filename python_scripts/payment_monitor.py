"""
KOLESTECH PAYMENT MONITOR
Модуль для мониторинга платежей через Telegram Stars и CryptoPay
"""

import asyncio
import json
import hmac
import hashlib
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
import logging

import httpx
from fastapi import HTTPException, Request, BackgroundTasks
from sqlalchemy import select, update

from config import settings
from database import Database
from models import Payment, User

logger = logging.getLogger(__name__)


class PaymentMonitor:
    """Класс для мониторинга платежей"""
    
    def __init__(self):
        self.db = None
        self.http_client = None
        self.webhook_secret = None
        self.active_subscriptions = {}
        self.payment_callbacks = {}
        
        logger.info("Инициализирован PaymentMonitor")
    
    async def initialize(self, db: Database):
        """Инициализировать мониторинг платежей"""
        self.db = db
        self.http_client = httpx.AsyncClient(timeout=30.0)
        await self._load_active_subscriptions()
        logger.info("PaymentMonitor инициализирован")
    
    async def _load_active_subscriptions(self):
        """Загрузить активные подписки"""
        if not self.db:
            return
        
        try:
            async with self.db.get_session() as session:
                # Получаем активные платежи
                stmt = select(Payment).where(
                    Payment.status == "completed",
                    Payment.expires_at > datetime.utcnow()
                )
                
                result = await session.execute(stmt)
                payments = result.scalars().all()
                
                for payment in payments:
                    self.active_subscriptions[payment.user_id] = {
                        'plan_id': payment.plan_id,
                        'expires_at': payment.expires_at,
                        'payment_id': payment.id
                    }
                
                logger.info(f"Загружено {len(payments)} активных подписок")
                
        except Exception as e:
            logger.error(f"Ошибка загрузки подписок: {e}")
    
    async def create_subscription(
        self,
        user_id: int,
        plan_id: str,
        provider: str = None
    ) -> Dict[str, Any]:
        """Создать подписку (платеж)"""
        
        if plan_id not in settings.PLANS:
            raise HTTPException(
                status_code=400,
                detail="Неверный ID тарифа"
            )
        
        plan = settings.PLANS[plan_id]
        
        try:
            # Создаем запись о платеже в БД
            if self.db:
                payment = await self.db.create_payment(
                    user_id=user_id,
                    plan_id=plan_id,
                    amount=plan['price'],
                    currency=settings.DEFAULT_CURRENCY
                )
                payment_id = payment.id
            else:
                payment_id = f"temp_{user_id}_{int(datetime.now().timestamp())}"
            
            # Создаем платеж в платежной системе
            if provider == "cryptopay" and settings.CRYPTOPAY_API_KEY:
                payment_data = await self._create_cryptopay_payment(
                    amount=plan['price'],
                    currency=settings.DEFAULT_CURRENCY,
                    description=f"Подписка {plan['name']} - KolesTech"
                )
            else:
                # Telegram Stars по умолчанию
                payment_data = await self._create_telegram_stars_payment(
                    amount=plan['price'],
                    description=f"Подписка {plan['name']}",
                    user_id=user_id,
                    payment_id=payment_id
                )
            
            # Сохраняем external_id если есть
            if payment_data.get('external_id') and self.db:
                async with self.db.get_session() as session:
                    stmt = update(Payment).where(
                        Payment.id == payment_id
                    ).values(
                        external_id=payment_data['external_id'],
                        provider=provider or settings.PAYMENT_PROVIDER,
                        payment_url=payment_data.get('payment_url')
                    )
                    
                    await session.execute(stmt)
                    await session.commit()
            
            logger.info(f"Создана подписка: user={user_id}, plan={plan_id}, payment_id={payment_id}")
            
            return {
                'success': True,
                'payment_id': payment_id,
                'external_id': payment_data.get('external_id'),
                'payment_url': payment_data.get('payment_url'),
                'amount': plan['price'],
                'currency': settings.DEFAULT_CURRENCY,
                'plan': plan,
                'provider': provider or settings.PAYMENT_PROVIDER
            }
            
        except Exception as e:
            logger.error(f"Ошибка создания подписки: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Ошибка создания платежа: {str(e)}"
            )
    
    async def _create_telegram_stars_payment(
        self,
        amount: float,
        description: str,
        user_id: int,
        payment_id: str
    ) -> Dict[str, Any]:
        """Создать платеж через Telegram Stars"""
        
        # В реальном проекте здесь будет интеграция с Telegram Stars API
        # Это заглушка для демонстрации
        
        stars_amount = int(amount * 100)  # Конвертация в центы
        
        return {
            'external_id': f"stars_{payment_id}",
            'payment_url': f"https://t.me/{settings.TELEGRAM_STARS_CHANNEL}?start={payment_id}",
            'amount': amount,
            'currency': settings.DEFAULT_CURRENCY,
            'provider': 'telegram_stars',
            'instructions': f"Переведите {stars_amount} Stars на канал {settings.TELEGRAM_STARS_CHANNEL} с комментарием {payment_id}"
        }
    
    async def _create_cryptopay_payment(
        self,
        amount: float,
        currency: str,
        description: str
    ) -> Dict[str, Any]:
        """Создать платеж через CryptoPay"""
        
        try:
            headers = {
                'Crypto-Pay-API-Token': settings.CRYPTOPAY_API_KEY
            }
            
            data = {
                'amount': str(amount),
                'currency': currency.upper(),
                'description': description,
                'expires_in': 3600  # 1 час
            }
            
            response = await self.http_client.post(
                f"{settings.CRYPTOPAY_API_URL}/createInvoice",
                headers=headers,
                json=data
            )
            
            if response.status_code == 200:
                result = response.json()
                if result.get('ok'):
                    invoice = result['result']
                    return {
                        'external_id': invoice['invoice_id'],
                        'payment_url': invoice['pay_url'],
                        'amount': amount,
                        'currency': currency,
                        'provider': 'cryptopay'
                    }
            
            raise Exception(f"CryptoPay error: {response.text}")
            
        except Exception as e:
            logger.error(f"Ошибка создания платежа CryptoPay: {e}")
            raise
    
    async def verify_payment(
        self,
        payment_id: str,
        provider: str = None
    ) -> Dict[str, Any]:
        """Проверить статус платежа"""
        
        try:
            if provider == "cryptopay" or (not provider and settings.CRYPTOPAY_API_KEY):
                return await self._verify_cryptopay_payment(payment_id)
            else:
                return await self._verify_telegram_stars_payment(payment_id)
                
        except Exception as e:
            logger.error(f"Ошибка проверки платежа: {e}")
            return {'status': 'error', 'message': str(e)}
    
    async def _verify_telegram_stars_payment(self, payment_id: str) -> Dict[str, Any]:
        """Проверить платеж Telegram Stars"""
        
        # В реальном проекте здесь будет проверка через Telegram API
        # Это заглушка для демонстрации
        
        if self.db:
            async with self.db.get_session() as session:
                stmt = select(Payment).where(Payment.id == payment_id)
                result = await session.execute(stmt)
                payment = result.scalar_one_or_none()
                
                if payment:
                    # Имитация проверки
                    if payment.status == "completed":
                        return {
                            'status': 'completed',
                            'payment_id': payment_id,
                            'amount': payment.amount,
                            'currency': payment.currency,
                            'user_id': payment.user_id
                        }
                    else:
                        return {
                            'status': payment.status,
                            'payment_id': payment_id
                        }
        
        return {'status': 'not_found'}
    
    async def _verify_cryptopay_payment(self, invoice_id: str) -> Dict[str, Any]:
        """Проверить платеж CryptoPay"""
        
        try:
            headers = {
                'Crypto-Pay-API-Token': settings.CRYPTOPAY_API_KEY
            }
            
            response = await self.http_client.get(
                f"{settings.CRYPTOPAY_API_URL}/getInvoices",
                headers=headers,
                params={'invoice_ids': invoice_id}
            )
            
            if response.status_code == 200:
                result = response.json()
                if result.get('ok') and result['result']['items']:
                    invoice = result['result']['items'][0]
                    
                    status_map = {
                        'active': 'pending',
                        'paid': 'completed',
                        'expired': 'failed'
                    }
                    
                    return {
                        'status': status_map.get(invoice['status'], invoice['status']),
                        'payment_id': invoice_id,
                        'amount': float(invoice['amount']),
                        'currency': invoice['asset'],
                        'paid_at': invoice.get('paid_at')
                    }
            
            return {'status': 'not_found'}
            
        except Exception as e:
            logger.error(f"Ошибка проверки платежа CryptoPay: {e}")
            return {'status': 'error', 'message': str(e)}
    
    async def process_webhook(
        self,
        request: Request,
        provider: str
    ) -> Dict[str, Any]:
        """Обработать webhook от платежной системы"""
        
        try:
            if provider == "cryptopay":
                return await self._process_cryptopay_webhook(request)
            elif provider == "telegram_stars":
                return await self._process_telegram_stars_webhook(request)
            else:
                raise HTTPException(status_code=400, detail="Неподдерживаемый провайдер")
                
        except Exception as e:
            logger.error(f"Ошибка обработки webhook: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def _process_cryptopay_webhook(self, request: Request) -> Dict[str, Any]:
        """Обработать webhook от CryptoPay"""
        
        # Проверяем подпись
        signature = request.headers.get('Crypto-Pay-API-Signature')
        body = await request.body()
        
        if not self._verify_cryptopay_signature(body, signature):
            raise HTTPException(status_code=401, detail="Invalid signature")
        
        data = json.loads(body)
        update_type = data.get('update_type')
        
        if update_type == 'invoice_paid':
            invoice = data.get('payload', {}).get('invoice', {})
            
            # Находим платеж по external_id
            if self.db:
                async with self.db.get_session() as session:
                    stmt = select(Payment).where(
                        Payment.external_id == str(invoice.get('invoice_id'))
                    )
                    result = await session.execute(stmt)
                    payment = result.scalar_one_or_none()
                    
                    if payment:
                        # Обновляем статус платежа
                        await self.db.update_payment_status(
                            payment_id=payment.id,
                            status="completed",
                            external_id=str(invoice.get('invoice_id'))
                        )
                        
                        # Обновляем тариф пользователя
                        await self._update_user_plan(payment.user_id, payment.plan_id)
                        
                        logger.info(f"Платеж подтвержден через webhook: {payment.id}")
                        
                        return {
                            'success': True,
                            'payment_id': payment.id,
                            'status': 'completed'
                        }
        
        return {'success': True, 'processed': False}
    
    async def _process_telegram_stars_webhook(self, request: Request) -> Dict[str, Any]:
        """Обработать webhook от Telegram Stars"""
        
        # В реальном проекте здесь будет обработка webhook от Telegram
        # Это заглушка для демонстрации
        
        data = await request.json()
        
        # Имитация обработки
        payment_id = data.get('payment_id')
        if payment_id and self.db:
            async with self.db.get_session() as session:
                stmt = select(Payment).where(Payment.id == payment_id)
                result = await session.execute(stmt)
                payment = result.scalar_one_or_none()
                
                if payment and payment.status == "pending":
                    await self.db.update_payment_status(
                        payment_id=payment.id,
                        status="completed"
                    )
                    
                    await self._update_user_plan(payment.user_id, payment.plan_id)
                    
                    logger.info(f"Платеж Telegram Stars подтвержден: {payment.id}")
                    
                    return {
                        'success': True,
                        'payment_id': payment.id,
                        'status': 'completed'
                    }
        
        return {'success': True, 'processed': False}
    
    def _verify_cryptopay_signature(self, body: bytes, signature: str) -> bool:
        """Проверить подпись CryptoPay"""
        
        if not signature:
            return False
        
        secret = settings.CRYPTOPAY_API_KEY.encode()
        expected_signature = hmac.new(secret, body, hashlib.sha256).hexdigest()
        
        return hmac.compare_digest(signature, expected_signature)
    
    async def _update_user_plan(self, user_id: int, plan_id: str):
        """Обновить тариф пользователя"""
        
        try:
            if self.db:
                async with self.db.get_session() as session:
                    # Обновляем план пользователя
                    from sqlalchemy import update
                    
                    stmt = update(User).where(
                        User.id == user_id
                    ).values(
                        plan=plan_id,
                        updated_at=datetime.utcnow()
                    )
                    
                    await session.execute(stmt)
                    
                    # Добавляем подписку в active_subscriptions
                    expires_at = datetime.utcnow() + timedelta(days=30)  # Месячная подписка
                    
                    self.active_subscriptions[user_id] = {
                        'plan_id': plan_id,
                        'expires_at': expires_at,
                        'updated_at': datetime.utcnow()
                    }
                    
                    await session.commit()
                    
                    logger.info(f"Обновлен тариф пользователя {user_id} на {plan_id}")
                    
        except Exception as e:
            logger.error(f"Ошибка обновления тарифа пользователя: {e}")
    
    async def check_expired_subscriptions(self):
        """Проверить истекшие подписки"""
        
        try:
            current_time = datetime.utcnow()
            expired_users = []
            
            for user_id, subscription in list(self.active_subscriptions.items()):
                if subscription['expires_at'] < current_time:
                    # Подписка истекла
                    expired_users.append(user_id)
                    
                    # Возвращаем на бесплатный тариф
                    if self.db:
                        async with self.db.get_session() as session:
                            from sqlalchemy import update
                            
                            stmt = update(User).where(
                                User.id == user_id
                            ).values(
                                plan="free",
                                updated_at=current_time
                            )
                            
                            await session.execute(stmt)
                            await session.commit()
                    
                    logger.info(f"Подписка пользователя {user_id} истекла")
            
            # Удаляем истекшие подписки из активных
            for user_id in expired_users:
                if user_id in self.active_subscriptions:
                    del self.active_subscriptions[user_id]
            
            return len(expired_users)
            
        except Exception as e:
            logger.error(f"Ошибка проверки истекших подписок: {e}")
            return 0
    
    async def get_user_subscription(self, user_id: int) -> Dict[str, Any]:
        """Получить информацию о подписке пользователя"""
        
        try:
            subscription = self.active_subscriptions.get(user_id)
            
            if not subscription and self.db:
                async with self.db.get_session() as session:
                    stmt = select(User).where(User.id == user_id)
                    result = await session.execute(stmt)
                    user = result.scalar_one_or_none()
                    
                    if user:
                        subscription = {
                            'plan_id': user.plan,
                            'expires_at': None,
                            'is_active': user.plan != "free"
                        }
            
            if subscription:
                current_plan = settings.PLANS.get(subscription['plan_id'], settings.PLANS['free'])
                
                return {
                    'plan_id': subscription['plan_id'],
                    'plan_name': current_plan['name'],
                    'price': current_plan['price'],
                    'features': current_plan['features'],
                    'expires_at': subscription.get('expires_at'),
                    'is_active': subscription.get('is_active', True),
                    'days_remaining': self._calculate_days_remaining(subscription.get('expires_at'))
                }
            
            return {
                'plan_id': 'free',
                'plan_name': 'Бесплатный',
                'price': 0,
                'features': settings.PLANS['free']['features'],
                'expires_at': None,
                'is_active': False,
                'days_remaining': None
            }
            
        except Exception as e:
            logger.error(f"Ошибка получения подписки пользователя: {e}")
            return {}
    
    def _calculate_days_remaining(self, expires_at: Optional[datetime]) -> Optional[int]:
        """Рассчитать оставшиеся дни подписки"""
        
        if not expires_at:
            return None
        
        current_time = datetime.utcnow()
        if expires_at < current_time:
            return 0
        
        delta = expires_at - current_time
        return delta.days
    
    async def get_payment_history(
        self,
        user_id: int,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Получить историю платежей пользователя"""
        
        if not self.db:
            return []
        
        try:
            async with self.db.get_session() as session:
                stmt = select(Payment).where(
                    Payment.user_id == user_id
                ).order_by(
                    Payment.created_at.desc()
                ).limit(limit)
                
                result = await session.execute(stmt)
                payments = result.scalars().all()
                
                history = []
                for payment in payments:
                    plan = settings.PLANS.get(payment.plan_id, settings.PLANS['free'])
                    
                    history.append({
                        'id': payment.id,
                        'plan_id': payment.plan_id,
                        'plan_name': plan['name'],
                        'amount': payment.amount,
                        'currency': payment.currency,
                        'status': payment.status,
                        'provider': payment.provider,
                        'created_at': payment.created_at.isoformat() if payment.created_at else None,
                        'completed_at': payment.completed_at.isoformat() if payment.completed_at else None,
                        'external_id': payment.external_id
                    })
                
                return history
                
        except Exception as e:
            logger.error(f"Ошибка получения истории платежей: {e}")
            return []
    
    async def refund_payment(
        self,
        payment_id: str,
        reason: str = None
    ) -> Dict[str, Any]:
        """Вернуть платеж"""
        
        try:
            if self.db:
                async with self.db.get_session() as session:
                    stmt = select(Payment).where(Payment.id == payment_id)
                    result = await session.execute(stmt)
                    payment = result.scalar_one_or_none()
                    
                    if not payment:
                        raise ValueError("Платеж не найден")
                    
                    if payment.status != "completed":
                        raise ValueError("Можно вернуть только завершенные платежи")
                    
                    # Проверяем, не прошло ли 14 дней
                    if payment.completed_at:
                        refund_deadline = payment.completed_at + timedelta(days=14)
                        if datetime.utcnow() > refund_deadline:
                            raise ValueError("Срок возврата истек (14 дней)")
                    
                    # Обновляем статус платежа
                    update_stmt = update(Payment).where(
                        Payment.id == payment_id
                    ).values(
                        status="refunded",
                        updated_at=datetime.utcnow()
                    )
                    
                    await session.execute(update_stmt)
                    
                    # Возвращаем пользователя на бесплатный тариф
                    await self._update_user_plan(payment.user_id, "free")
                    
                    await session.commit()
                    
                    logger.info(f"Платеж {payment_id} возвращен")
                    
                    return {
                        'success': True,
                        'payment_id': payment_id,
                        'refunded_amount': payment.amount,
                        'currency': payment.currency,
                        'reason': reason
                    }
            
            return {'success': False, 'error': 'Database not initialized'}
            
        except Exception as e:
            logger.error(f"Ошибка возврата платежа: {e}")
            return {'success': False, 'error': str(e)}
    
    async def get_revenue_stats(
        self,
        start_date: datetime = None,
        end_date: datetime = None
    ) -> Dict[str, Any]:
        """Получить статистику по доходам"""
        
        if not self.db:
            return {}
        
        try:
            if not start_date:
                start_date = datetime.utcnow() - timedelta(days=30)
            if not end_date:
                end_date = datetime.utcnow()
            
            async with self.db.get_session() as session:
                from sqlalchemy import func
                
                # Общая статистика
                total_stmt = select(
                    func.count(Payment.id),
                    func.sum(Payment.amount)
                ).where(
                    Payment.status == "completed",
                    Payment.created_at.between(start_date, end_date)
                )
                
                total_result = await session.execute(total_stmt)
                total_count, total_amount = total_result.first()
                
                # По тарифам
                plan_stmt = select(
                    Payment.plan_id,
                    func.count(Payment.id),
                    func.sum(Payment.amount)
                ).where(
                    Payment.status == "completed",
                    Payment.created_at.between(start_date, end_date)
                ).group_by(Payment.plan_id)
                
                plan_result = await session.execute(plan_stmt)
                plan_stats = {}
                
                for plan_id, count, amount in plan_result:
                    plan_stats[plan_id] = {
                        'count': count or 0,
                        'amount': float(amount or 0),
                        'plan_name': settings.PLANS.get(plan_id, {}).get('name', 'Unknown')
                    }
                
                # Активные подписки
                active_subscriptions = len(self.active_subscriptions)
                
                return {
                    'period': {
                        'start': start_date.isoformat(),
                        'end': end_date.isoformat()
                    },
                    'total': {
                        'payments': total_count or 0,
                        'amount': float(total_amount or 0),
                        'currency': settings.DEFAULT_CURRENCY
                    },
                    'by_plan': plan_stats,
                    'active_subscriptions': active_subscriptions,
                    'avg_payment': float(total_amount or 0) / (total_count or 1)
                }
                
        except Exception as e:
            logger.error(f"Ошибка получения статистики доходов: {e}")
            return {}
    
    async def close(self):
        """Закрыть мониторинг платежей"""
        
        try:
            if self.http_client:
                await self.http_client.aclose()
            
            self.active_subscriptions.clear()
            self.payment_callbacks.clear()
            
            logger.info("PaymentMonitor закрыт")
            
        except Exception as e:
            logger.error(f"Ошибка закрытия PaymentMonitor: {e}")


# Утилиты для работы с платежами
async def validate_payment_credentials(
    provider: str,
    credentials: Dict[str, str]
) -> bool:
    """Проверить валидность платежных реквизитов"""
    
    if provider == "cryptopay":
        try:
            headers = {
                'Crypto-Pay-API-Token': credentials.get('api_key', '')
            }
            
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"{settings.CRYPTOPAY_API_URL}/getMe",
                    headers=headers
                )
                
                return response.status_code == 200 and response.json().get('ok', False)
                
        except Exception:
            return False
    
    elif provider == "telegram_stars":
        # Для Telegram Stars просто проверяем наличие канала
        return bool(credentials.get('channel_username'))
    
    return False


def format_currency(amount: float, currency: str) -> str:
    """Форматировать валюту"""
    
    currency_symbols = {
        'USD': '$',
        'EUR': '€',
        'RUB': '₽',
        'UAH': '₴',
        'KZT': '₸'
    }
    
    symbol = currency_symbols.get(currency.upper(), currency)
    
    if currency.upper() == 'USD':
        return f"{symbol}{amount:.2f}"
    elif currency.upper() == 'RUB':
        return f"{amount:.0f} {symbol}"
    else:
        return f"{amount:.2f} {symbol}"


# Справочники валют и провайдеров
CURRENCIES = {
    'USD': {'name': 'US Dollar', 'symbol': '$', 'decimals': 2},
    'EUR': {'name': 'Euro', 'symbol': '€', 'decimals': 2},
    'RUB': {'name': 'Russian Ruble', 'symbol': '₽', 'decimals': 2},
    'UAH': {'name': 'Ukrainian Hryvnia', 'symbol': '₴', 'decimals': 2},
    'KZT': {'name': 'Kazakhstani Tenge', 'symbol': '₸', 'decimals': 2}
}

PAYMENT_PROVIDERS = {
    'telegram_stars': {
        'name': 'Telegram Stars',
        'description': 'Встроенная платежная система Telegram',
        'currencies': ['USD'],
        'min_amount': 1.0,
        'max_amount': 1000.0,
        'fees': '5%',
        'supports_recurring': False
    },
    'cryptopay': {
        'name': 'CryptoPay',
        'description': 'Криптовалютные платежи',
        'currencies': ['BTC', 'ETH', 'USDT', 'TON'],
        'min_amount': 1.0,
        'max_amount': 10000.0,
        'fees': '0.95%',
        'supports_recurring': True
    }
}
