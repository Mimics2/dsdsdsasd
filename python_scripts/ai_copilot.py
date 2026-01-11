"""
KOLESTECH AI COPILOT
Модуль для работы с Gemini AI
"""

import asyncio
import json
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, AsyncGenerator
import logging

import google.generativeai as genai
from fastapi import HTTPException, BackgroundTasks
import httpx

from config import settings
from database import Database

logger = logging.getLogger(__name__)


class AICopilot:
    """Класс для работы с Gemini AI"""
    
    def __init__(self):
        self.models = {}
        self.api_keys = settings.GEMINI_API_KEYS or [settings.GEMINI_API_KEY]
        self.current_key_index = 0
        self.rate_limit = {}
        self._init_models()
        
        logger.info(f"Инициализирован AICopilot с {len(self.api_keys)} API ключами")
    
    def _init_models(self):
        """Инициализировать модели Gemini"""
        for key in self.api_keys:
            if key:
                try:
                    genai.configure(api_key=key)
                    model = genai.GenerativeModel(settings.GEMINI_MODEL)
                    self.models[key] = model
                except Exception as e:
                    logger.error(f"Ошибка инициализации модели для ключа: {e}")
    
    def _get_next_key(self) -> Optional[str]:
        """Получить следующий доступный API ключ"""
        if not self.api_keys:
            return None
        
        # Найти ключ с наименьшим количеством запросов
        available_keys = []
        current_time = datetime.now()
        
        for key in self.api_keys:
            if not key:
                continue
            
            # Проверяем rate limit
            key_data = self.rate_limit.get(key, {
                'requests': 0,
                'reset_time': current_time + timedelta(hours=1)
            })
            
            # Если время сброса прошло, сбрасываем счетчик
            if current_time > key_data['reset_time']:
                key_data = {
                    'requests': 0,
                    'reset_time': current_time + timedelta(hours=1)
                }
                self.rate_limit[key] = key_data
            
            if key_data['requests'] < settings.GEMINI_RATE_LIMIT:
                available_keys.append(key)
        
        if not available_keys:
            # Если все ключи исчерпаны, возвращаем первый
            return self.api_keys[0]
        
        # Выбираем ключ с наименьшим количеством запросов
        available_keys.sort(key=lambda k: self.rate_limit.get(k, {}).get('requests', 0))
        return available_keys[0]
    
    def _increment_request_count(self, key: str):
        """Увеличить счетчик запросов для ключа"""
        if key not in self.rate_limit:
            self.rate_limit[key] = {
                'requests': 1,
                'reset_time': datetime.now() + timedelta(hours=1)
            }
        else:
            self.rate_limit[key]['requests'] += 1
    
    async def generate(
        self,
        prompt: str,
        tone: str = "casual",
        length: str = "medium",
        language: str = "ru",
        user_id: int = None,
        temperature: float = None
    ) -> Dict[str, Any]:
        """Сгенерировать текст с помощью AI"""
        
        api_key = self._get_next_key()
        if not api_key or api_key not in self.models:
            raise HTTPException(
                status_code=503,
                detail="AI сервис временно недоступен"
            )
        
        try:
            # Формируем промпт с учетом настроек
            enhanced_prompt = self._enhance_prompt(prompt, tone, length, language)
            
            # Генерируем контент
            start_time = datetime.now()
            
            model = self.models[api_key]
            generation_config = {
                'temperature': temperature or settings.GEMINI_TEMPERATURE,
                'max_output_tokens': settings.GEMINI_MAX_TOKENS,
            }
            
            response = await asyncio.to_thread(
                model.generate_content,
                enhanced_prompt,
                generation_config=generation_config
            )
            
            end_time = datetime.now()
            processing_time = (end_time - start_time).total_seconds()
            
            text = response.text if hasattr(response, 'text') else str(response)
            
            # Обрабатываем ответ
            processed_text = self._process_response(text, tone, language)
            
            # Считаем примерное количество токенов
            tokens_used = len(processed_text.split()) * 1.3  # Примерная оценка
            
            # Увеличиваем счетчик запросов
            self._increment_request_count(api_key)
            
            return {
                'text': processed_text,
                'tokens': int(tokens_used),
                'processing_time': processing_time,
                'model': settings.GEMINI_MODEL,
                'language': language,
                'tone': tone,
                'length': length
            }
            
        except Exception as e:
            logger.error(f"Ошибка генерации AI: {e}")
            
            # Пробуем следующий ключ
            if len(self.api_keys) > 1:
                self.current_key_index = (self.current_key_index + 1) % len(self.api_keys)
                return await self.generate(prompt, tone, length, language, user_id, temperature)
            
            raise HTTPException(
                status_code=500,
                detail=f"Ошибка генерации AI: {str(e)}"
            )
    
    async def generate_batch(
        self,
        prompts: List[str],
        tone: str = "casual",
        length: str = "medium",
        language: str = "ru",
        user_id: int = None
    ) -> List[Dict[str, Any]]:
        """Сгенерировать несколько текстов за один запрос"""
        
        if len(prompts) > 5:
            raise HTTPException(
                status_code=400,
                detail="Максимальное количество промптов в пакете: 5"
            )
        
        try:
            # Объединяем промпты
            batch_prompt = self._create_batch_prompt(prompts, tone, length, language)
            
            # Генерируем
            response = await self.generate(
                prompt=batch_prompt,
                tone=tone,
                length="long",  # Для батча нужен длинный ответ
                language=language,
                user_id=user_id,
                temperature=0.3  # Понижаем температуру для консистентности
            )
            
            # Разделяем ответ на части
            results = self._split_batch_response(response['text'], len(prompts))
            
            return [
                {
                    'original_prompt': prompts[i],
                    'text': results[i] if i < len(results) else "Ошибка обработки",
                    'tokens': len(results[i].split()) * 1.3 if i < len(results) else 0,
                    'processing_time': response['processing_time'] / len(prompts),
                    'model': response['model']
                }
                for i in range(len(prompts))
            ]
            
        except Exception as e:
            logger.error(f"Ошибка пакетной генерации: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Ошибка пакетной генерации: {str(e)}"
            )
    
    async def generate_stream(
        self,
        prompt: str,
        tone: str = "casual",
        length: str = "medium",
        language: str = "ru",
        user_id: int = None
    ) -> AsyncGenerator[str, None]:
        """Генерация текста в реальном времени (стриминг)"""
        
        api_key = self._get_next_key()
        if not api_key or api_key not in self.models:
            raise HTTPException(
                status_code=503,
                detail="AI сервис временно недоступен"
            )
        
        try:
            enhanced_prompt = self._enhance_prompt(prompt, tone, length, language)
            model = self.models[api_key]
            
            # Имитация стриминга (в реальности используйте streaming API)
            response = await asyncio.to_thread(
                model.generate_content,
                enhanced_prompt,
                generation_config={
                    'temperature': settings.GEMINI_TEMPERATURE,
                    'max_output_tokens': settings.GEMINI_MAX_TOKENS,
                }
            )
            
            text = response.text if hasattr(response, 'text') else str(response)
            
            # Разбиваем текст на части для имитации стриминга
            words = text.split()
            chunk_size = max(1, len(words) // 10)
            
            for i in range(0, len(words), chunk_size):
                chunk = ' '.join(words[i:i + chunk_size])
                yield chunk
                await asyncio.sleep(0.1)  # Задержка для эффекта стриминга
            
            # Увеличиваем счетчик запросов
            self._increment_request_count(api_key)
            
        except Exception as e:
            logger.error(f"Ошибка стриминга AI: {e}")
            yield "Ошибка генерации контента"
    
    async def analyze_content(
        self,
        text: str,
        analysis_type: str = "sentiment",
        language: str = "ru"
    ) -> Dict[str, Any]:
        """Проанализировать контент с помощью AI"""
        
        prompts = {
            "sentiment": f"Проанализируй тональность текста. Текст: {text}. Ответь в формате JSON: {{'sentiment': 'positive/negative/neutral', 'confidence': 0.0-1.0, 'key_phrases': []}}",
            "readability": f"Проанализируй читаемость текста. Текст: {text}. Ответь в формате JSON: {{'grade_level': 'school/college/professional', 'score': 0-100, 'suggestions': []}}",
            "seo": f"Проанализируй текст для SEO. Текст: {text}. Ответь в формате JSON: {{'keywords': [], 'density': {{}}, 'recommendations': []}}",
            "grammar": f"Проверь грамматику текста. Текст: {text}. Ответь в формате JSON: {{'errors': [], 'score': 0-100, 'corrections': []}}"
        }
        
        if analysis_type not in prompts:
            raise HTTPException(
                status_code=400,
                detail="Неподдерживаемый тип анализа"
            )
        
        try:
            response = await self.generate(
                prompt=prompts[analysis_type],
                tone="professional",
                length="short",
                language=language
            )
            
            # Парсим JSON ответ
            try:
                result = json.loads(response['text'])
                result['analysis_type'] = analysis_type
                result['processing_time'] = response['processing_time']
                return result
            except json.JSONDecodeError:
                # Если не JSON, возвращаем как текст
                return {
                    'analysis_type': analysis_type,
                    'result': response['text'],
                    'raw': response
                }
            
        except Exception as e:
            logger.error(f"Ошибка анализа контента: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Ошибка анализа контента: {str(e)}"
            )
    
    async def generate_hashtags(
        self,
        text: str,
        count: int = 10,
        language: str = "ru",
        platform: str = "telegram"
    ) -> List[str]:
        """Сгенерировать хештеги для текста"""
        
        prompt = f"Сгенерируй {count} релевантных хештегов для текста. Текст: {text}. Платформа: {platform}. Язык: {language}. Ответь только хештегами через запятую без лишнего текста."
        
        try:
            response = await self.generate(
                prompt=prompt,
                tone="professional",
                length="short",
                language=language,
                temperature=0.2
            )
            
            # Извлекаем хештеги из ответа
            text = response['text'].strip()
            hashtags = []
            
            for word in text.split(','):
                word = word.strip()
                if word.startswith('#'):
                    hashtags.append(word)
                elif word:
                    hashtags.append(f"#{word.replace(' ', '')}")
            
            # Убираем дубликаты и ограничиваем количество
            unique_hashtags = list(dict.fromkeys(hashtags))[:count]
            
            return unique_hashtags
            
        except Exception as e:
            logger.error(f"Ошибка генерации хештегов: {e}")
            
            # Возвращаем дефолтные хештеги при ошибке
            default_hashtags = [
                "#контент", "#текст", "#публикация",
                "#соцсети", "#медиа", "#информация"
            ]
            
            if language == "en":
                default_hashtags = [
                    "#content", "#text", "#post",
                    "#socialmedia", "#media", "#information"
                ]
            
            return default_hashtags[:count]
    
    async def rewrite_text(
        self,
        text: str,
        style: str = "professional",
        tone: str = "neutral",
        length: str = "same",
        language: str = "ru"
    ) -> Dict[str, Any]:
        """Переписать текст в другом стиле"""
        
        length_map = {
            "shorter": "сократи текст на 50%",
            "same": "сохрани оригинальную длину",
            "longer": "увеличь текст на 50%"
        }
        
        prompt = f"Перепиши текст в {style} стиле с {tone} тональностью. {length_map.get(length, 'сохрани длину')}. Оригинальный текст: {text}. Не добавляй пояснений, просто верни переписанный текст."
        
        try:
            response = await self.generate(
                prompt=prompt,
                tone=tone,
                length=length,
                language=language,
                temperature=0.7
            )
            
            # Сравниваем с оригиналом
            original_words = len(text.split())
            new_words = len(response['text'].split())
            
            return {
                'original': text,
                'rewritten': response['text'],
                'original_length': original_words,
                'new_length': new_words,
                'change_percent': ((new_words - original_words) / original_words * 100) if original_words > 0 else 0,
                'style': style,
                'tone': tone,
                'tokens': response['tokens']
            }
            
        except Exception as e:
            logger.error(f"Ошибка переписывания текста: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Ошибка переписывания текста: {str(e)}"
            )
    
    def _enhance_prompt(self, prompt: str, tone: str, length: str, language: str) -> str:
        """Улучшить промпт перед отправкой"""
        
        tone_map = {
            "casual": "неформальный, дружеский",
            "professional": "профессиональный, деловой",
            "friendly": "дружелюбный, теплый",
            "formal": "официальный, строгий",
            "humorous": "юмористический, с юмором",
            "inspirational": "вдохновляющий, мотивирующий"
        }
        
        length_map = {
            "short": "1-2 предложения",
            "medium": "3-5 предложений",
            "long": "абзац из 6-10 предложений",
            "very_long": "несколько абзацев"
        }
        
        language_map = {
            "ru": "русский",
            "en": "английский",
            "es": "испанский",
            "de": "немецкий",
            "fr": "французский"
        }
        
        enhanced = f"""
        Ты профессиональный копирайтер. Напиши текст по следующему запросу:
        
        Запрос: {prompt}
        
        Требования:
        - Тон: {tone_map.get(tone, tone)}
        - Длина: {length_map.get(length, length)}
        - Язык: {language_map.get(language, language)}
        - Стиль: современный, понятный
        - Формат: чистый текст без форматирования
        
        Не добавляй вводных фраз вроде "Вот текст:" или "Я написал:". Просто верни готовый текст.
        """
        
        return enhanced.strip()
    
    def _process_response(self, text: str, tone: str, language: str) -> str:
        """Обработать ответ от AI"""
        
        # Убираем лишние вводные фразы
        phrases_to_remove = [
            "Вот текст:", "Я написал:", "Текст:", "Результат:",
            "Here is the text:", "I wrote:", "Text:", "Result:"
        ]
        
        for phrase in phrases_to_remove:
            if text.startswith(phrase):
                text = text[len(phrase):].strip()
        
        # Очищаем текст
        text = text.strip()
        
        # Если текст слишком короткий для запрошенной длины, добавляем больше
        sentences = text.split('.')
        if tone == "long" and len(sentences) < 3:
            # Добавляем дополнительные предложения
            text += " " + " ".join(sentences[:2])
        
        return text
    
    def _create_batch_prompt(self, prompts: List[str], tone: str, length: str, language: str) -> str:
        """Создать промпт для пакетной обработки"""
        
        prompts_text = "\n".join([f"{i+1}. {prompt}" for i, prompt in enumerate(prompts)])
        
        return f"""
        Сгенерируй текст для каждого из следующих запросов:
        
        {prompts_text}
        
        Требования для всех текстов:
        - Тон: {tone}
        - Длина: {length}
        - Язык: {language}
        
        Формат ответа:
        [ТЕКСТ 1]
        (пустая строка)
        [ТЕКСТ 2]
        (пустая строка)
        ...
        [ТЕКСТ {len(prompts)}]
        
        Не добавляй никаких пояснений или номеров, только тексты разделенные пустой строкой.
        """
    
    def _split_batch_response(self, text: str, count: int) -> List[str]:
        """Разделить пакетный ответ на части"""
        
        # Разделяем по двум переносам строки
        parts = text.split('\n\n')
        
        if len(parts) >= count:
            return parts[:count]
        
        # Если разделение не сработало, пробуем по одному переносу
        parts = text.split('\n')
        
        # Объединяем строки обратно в нужное количество частей
        if len(parts) < count:
            return [text] * count
        
        # Распределяем строки равномерно
        result = []
        chunk_size = len(parts) // count
        
        for i in range(count):
            start_idx = i * chunk_size
            end_idx = start_idx + chunk_size if i < count - 1 else len(parts)
            result.append(' '.join(parts[start_idx:end_idx]))
        
        return result
    
    def get_usage_stats(self) -> Dict[str, Any]:
        """Получить статистику использования API"""
        
        current_time = datetime.now()
        stats = {
            'total_keys': len(self.api_keys),
            'active_keys': 0,
            'total_requests': 0,
            'keys': {}
        }
        
        for key in self.api_keys:
            if not key:
                continue
            
            key_data = self.rate_limit.get(key, {
                'requests': 0,
                'reset_time': current_time + timedelta(hours=1)
            })
            
            stats['keys'][key[-8:]] = {  # Показываем только последние 8 символов
                'requests': key_data['requests'],
                'limit': settings.GEMINI_RATE_LIMIT,
                'remaining': max(0, settings.GEMINI_RATE_LIMIT - key_data['requests']),
                'reset_in': max(0, (key_data['reset_time'] - current_time).total_seconds() / 60)
            }
            
            if key_data['requests'] < settings.GEMINI_RATE_LIMIT:
                stats['active_keys'] += 1
            
            stats['total_requests'] += key_data['requests']
        
        return stats
    
    async def close(self):
        """Очистка ресурсов"""
        self.models.clear()
        self.rate_limit.clear()
        logger.info("AICopilot закрыт")


# Утилиты для работы с текстом
async def summarize_text(text: str, max_length: int = 200) -> str:
    """Суммаризировать текст"""
    
    if len(text) <= max_length:
        return text
    
    copilot = AICopilot()
    try:
        prompt = f"Суммаризируй следующий текст до {max_length} символов: {text}"
        response = await copilot.generate(prompt, "professional", "short", "ru")
        return response['text'][:max_length]
    finally:
        await copilot.close()


async def translate_text(text: str, target_language: str, source_language: str = "auto") -> str:
    """Перевести текст"""
    
    if not text.strip():
        return text
    
    copilot = AICopilot()
    try:
        prompt = f"Переведи текст с {source_language} на {target_language}: {text}"
        response = await copilot.generate(prompt, "formal", "same", target_language)
        return response['text']
    finally:
        await copilot.close()


# Предустановленные шаблоны для разных платформ
TEMPLATES = {
    "telegram": {
        "news": "📰 Шаблон новостного поста",
        "announcement": "📢 Шаблон анонса",
        "promotion": "🔥 Шаблон промо-поста",
        "question": "❓ Шаблон вопроса для вовлечения",
        "poll": "📊 Шаблон опроса"
    },
    "instagram": {
        "post": "📷 Шаблон поста",
        "story": "📱 Шаблон сторис",
        "reels": "🎬 Шаблон рилса"
    },
    "youtube": {
        "description": "📝 Шаблон описания видео",
        "title": "🎯 Шаблон заголовка",
        "comment": "💬 Шаблон комментария"
    }
}
