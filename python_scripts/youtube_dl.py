"""
KOLESTECH YOUTUBE DOWNLOADER
Модуль для загрузки видео с YouTube и других платформ
"""

import asyncio
import os
import json
import subprocess
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
import tempfile
import logging

import yt_dlp
from fastapi import HTTPException

from config import settings
from database import Database

logger = logging.getLogger(__name__)

class YouTubeDownloader:
    """Класс для загрузки видео с YouTube"""
    
    def __init__(self):
        self.download_dir = Path(settings.YTDLP_PATH)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        
        # Ограничения по форматам в зависимости от тарифа
        self.quality_limits = {
            "free": "720",
            "standard": "1080",
            "pro": "2160"
        }
        
        # Поддерживаемые форматы
        self.supported_formats = ["mp4", "mp3", "webm", "m4a"]
        
        logger.info(f"Инициализирован YouTubeDownloader. Папка загрузок: {self.download_dir}")
    
    async def download(
        self,
        url: str,
        format: str = "mp4",
        quality: str = "720",
        user_id: int = None,
        extract_audio: bool = False
    ) -> Dict[str, Any]:
        """Загрузить видео с YouTube"""
        
        # Проверяем URL
        if not self._validate_url(url):
            raise HTTPException(
                status_code=400,
                detail="Неподдерживаемый URL или неверный формат"
            )
        
        # Проверяем формат
        if format not in self.supported_formats:
            raise HTTPException(
                status_code=400,
                detail=f"Неподдерживаемый формат. Доступные: {', '.join(self.supported_formats)}"
            )
        
        # Создаем папку для пользователя
        user_dir = self.download_dir / str(user_id) if user_id else self.download_dir
        user_dir.mkdir(exist_ok=True)
        
        # Создаем временную папку для загрузки
        temp_dir = tempfile.mkdtemp(dir=user_dir)
        
        try:
            # Опции для yt-dlp
            ydl_opts = self._get_ydl_opts(
                format=format,
                quality=quality,
                output_dir=temp_dir,
                extract_audio=extract_audio
            )
            
            # Получаем информацию о видео
            info = await self._get_video_info(url, ydl_opts)
            
            # Проверяем размер файла
            if self._check_file_size_limit(info, user_id):
                raise HTTPException(
                    status_code=400,
                    detail="Размер видео превышает лимит вашего тарифа"
                )
            
            # Загружаем видео
            result = await self._download_video(url, ydl_opts, info)
            
            # Перемещаем файл в постоянную папку
            final_path = await self._move_to_final_location(
                temp_dir, 
                user_dir, 
                info, 
                format
            )
            
            # Очищаем временную папку
            shutil.rmtree(temp_dir, ignore_errors=True)
            
            return {
                "success": True,
                "title": info.get("title", "Без названия"),
                "duration": info.get("duration", 0),
                "quality": quality,
                "format": format,
                "size": self._get_file_size(final_path),
                "path": str(final_path),
                "thumbnail": info.get("thumbnail"),
                "uploader": info.get("uploader"),
                "url": url
            }
            
        except Exception as e:
            # Очищаем временную папку при ошибке
            shutil.rmtree(temp_dir, ignore_errors=True)
            logger.error(f"Ошибка загрузки видео: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Ошибка загрузки видео: {str(e)}"
            )
    
    async def get_video_info(self, url: str) -> Dict[str, Any]:
        """Получить информацию о видео без загрузки"""
        try:
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'skip_download': True,
                'extract_flat': False,
            }
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                
                # Получаем доступные форматы
                formats = []
                if 'formats' in info:
                    for f in info['formats']:
                        if f.get('vcodec') != 'none' or f.get('acodec') != 'none':
                            formats.append({
                                'format_id': f['format_id'],
                                'ext': f.get('ext', 'unknown'),
                                'resolution': f.get('resolution', 'unknown'),
                                'filesize': f.get('filesize'),
                                'vcodec': f.get('vcodec'),
                                'acodec': f.get('acodec')
                            })
                
                return {
                    'title': info.get('title', 'Без названия'),
                    'duration': info.get('duration', 0),
                    'uploader': info.get('uploader', 'Неизвестно'),
                    'view_count': info.get('view_count', 0),
                    'like_count': info.get('like_count', 0),
                    'thumbnail': info.get('thumbnail'),
                    'description': info.get('description', '')[:500] + '...' if info.get('description') else '',
                    'formats': formats,
                    'webpage_url': info.get('webpage_url', url),
                    'upload_date': info.get('upload_date', '')
                }
                
        except Exception as e:
            logger.error(f"Ошибка получения информации о видео: {e}")
            raise HTTPException(
                status_code=400,
                detail=f"Не удалось получить информацию о видео: {str(e)}"
            )
    
    async def download_playlist(
        self,
        playlist_url: str,
        format: str = "mp4",
        quality: str = "720",
        user_id: int = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Загрузить плейлист"""
        try:
            # Получаем информацию о плейлисте
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'skip_download': True,
                'extract_flat': True,
                'playlist_items': f'1-{limit}'
            }
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(playlist_url, download=False)
                
                if 'entries' not in info:
                    raise HTTPException(
                        status_code=400,
                        detail="Не удалось получить список видео из плейлиста"
                    )
                
                # Загружаем каждое видео
                results = []
                for entry in info['entries']:
                    if entry:
                        try:
                            video_url = entry.get('url') or f"https://youtube.com/watch?v={entry.get('id')}"
                            result = await self.download(
                                url=video_url,
                                format=format,
                                quality=quality,
                                user_id=user_id
                            )
                            results.append(result)
                        except Exception as e:
                            logger.error(f"Ошибка загрузки видео из плейлиста: {e}")
                            continue
                
                return results
                
        except Exception as e:
            logger.error(f"Ошибка загрузки плейлиста: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Ошибка загрузки плейлиста: {str(e)}"
            )
    
    async def extract_audio(
        self,
        url: str,
        format: str = "mp3",
        bitrate: str = "192",
        user_id: int = None
    ) -> Dict[str, Any]:
        """Извлечь аудио из видео"""
        if format not in ["mp3", "m4a", "wav", "flac"]:
            raise HTTPException(
                status_code=400,
                detail="Неподдерживаемый аудио формат"
            )
        
        try:
            result = await self.download(
                url=url,
                format=format,
                quality="bestaudio",
                user_id=user_id,
                extract_audio=True
            )
            
            result["bitrate"] = bitrate
            return result
            
        except Exception as e:
            logger.error(f"Ошибка извлечения аудио: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Ошибка извлечения аудио: {str(e)}"
            )
    
    def _validate_url(self, url: str) -> bool:
        """Проверить валидность URL"""
        supported_domains = [
            "youtube.com",
            "youtu.be",
            "vk.com",
            "dzen.ru",
            "rutube.ru",
            "vimeo.com",
            "tiktok.com",
            "instagram.com"
        ]
        
        return any(domain in url for domain in supported_domains)
    
    def _get_ydl_opts(
        self,
        format: str,
        quality: str,
        output_dir: str,
        extract_audio: bool = False
    ) -> Dict[str, Any]:
        """Получить опции для yt-dlp"""
        
        # Определяем формат для yt-dlp
        if extract_audio:
            format_spec = "bestaudio"
            postprocessors = [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': format,
                'preferredquality': quality if quality.isdigit() else '192'
            }]
        else:
            if quality == "best":
                format_spec = "best"
            else:
                format_spec = f"best[height<={quality}]/best"
            
            postprocessors = []
            if format != "mp4":
                postprocessors.append({
                    'key': 'FFmpegVideoConvertor',
                    'preferedformat': format
                })
        
        return {
            'format': format_spec,
            'outtmpl': f'{output_dir}/%(title)s.%(ext)s',
            'quiet': True,
            'no_warnings': True,
            'ignoreerrors': False,
            'nooverwrites': True,
            'continuedl': True,
            'noprogress': True,
            'socket_timeout': 30,
            'retries': 3,
            'fragment_retries': 3,
            'skip_unavailable_fragments': True,
            'keepvideo': not extract_audio,
            'postprocessors': postprocessors,
            'progress_hooks': [self._progress_hook],
            'cookiefile': None,
            'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
    
    async def _get_video_info(self, url: str, ydl_opts: Dict) -> Dict[str, Any]:
        """Получить информацию о видео"""
        loop = asyncio.get_event_loop()
        
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = await loop.run_in_executor(
                    None,
                    ydl.extract_info,
                    url,
                    False  # download=False
                )
                return info
        except Exception as e:
            raise Exception(f"Не удалось получить информацию о видео: {str(e)}")
    
    async def _download_video(self, url: str, ydl_opts: Dict, info: Dict) -> Dict[str, Any]:
        """Загрузить видео"""
        loop = asyncio.get_event_loop()
        
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                await loop.run_in_executor(
                    None,
                    ydl.download,
                    [url]
                )
                
                # Получаем путь к скачанному файлу
                downloaded_files = list(Path(ydl_opts['outtmpl'].split('/')[0]).glob('*'))
                if not downloaded_files:
                    raise Exception("Файл не был скачан")
                
                return {
                    "files": downloaded_files,
                    "info": info
                }
                
        except Exception as e:
            raise Exception(f"Ошибка загрузки видео: {str(e)}")
    
    async def _move_to_final_location(
        self,
        temp_dir: str,
        user_dir: Path,
        info: Dict,
        format: str
    ) -> Path:
        """Переместить файл в постоянную папку"""
        temp_path = Path(temp_dir)
        files = list(temp_path.glob('*'))
        
        if not files:
            raise Exception("Не найден скачанный файл")
        
        # Создаем безопасное имя файла
        title = info.get('title', 'video')
        safe_title = "".join(
            c for c in title if c.isalnum() or c in (' ', '-', '_')
        ).rstrip()
        
        # Ограничиваем длину имени
        if len(safe_title) > 100:
            safe_title = safe_title[:100]
        
        # Добавляем дату для уникальности
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{safe_title}_{timestamp}.{format}"
        
        # Убираем лишние пробелы
        filename = filename.replace('  ', ' ').replace(' ', '_')
        
        final_path = user_dir / filename
        
        # Перемещаем файл
        files[0].rename(final_path)
        
        return final_path
    
    def _progress_hook(self, d: Dict):
        """Хук для отслеживания прогресса загрузки"""
        if d['status'] == 'downloading':
            percent = d.get('_percent_str', '0%').strip('%')
            speed = d.get('_speed_str', 'N/A')
            eta = d.get('_eta_str', 'N/A')
            
            logger.debug(f"Загрузка: {percent}% | Скорость: {speed} | Осталось: {eta}")
        
        elif d['status'] == 'finished':
            logger.debug("Загрузка завершена, начата постобработка...")
    
    def _check_file_size_limit(self, info: Dict, user_id: int = None) -> bool:
        """Проверить лимит размера файла"""
        # В реальной реализации здесь была бы проверка тарифа пользователя
        # и лимитов размера файла
        
        filesize = info.get('filesize') or info.get('filesize_approx')
        if not filesize:
            return False
        
        # Пример: для бесплатного тарифа лимит 200MB
        max_size = 200 * 1024 * 1024  # 200MB
        
        return filesize > max_size
    
    def _get_file_size(self, filepath: Path) -> str:
        """Получить размер файла в читаемом формате"""
        size_bytes = filepath.stat().st_size
        
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        
        return f"{size_bytes:.1f} TB"
    
    async def cleanup_old_files(self, days: int = 7):
        """Очистить старые файлы"""
        try:
            cutoff_date = datetime.now().timestamp() - (days * 24 * 60 * 60)
            
            for file_path in self.download_dir.rglob('*'):
                if file_path.is_file():
                    if file_path.stat().st_mtime < cutoff_date:
                        file_path.unlink()
                        logger.debug(f"Удален старый файл: {file_path}")
            
            # Удаляем пустые папки
            for folder in self.download_dir.rglob('*'):
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
                    
        except Exception as e:
            logger.error(f"Ошибка очистки старых файлов: {e}")
    
    async def close(self):
        """Очистка ресурсов"""
        # Очищаем временные файлы старше 1 дня
        await self.cleanup_old_files(days=1)
        logger.info("YouTubeDownloader закрыт")

# Утилиты для работы с форматами
def get_supported_platforms() -> List[Dict[str, Any]]:
    """Получить список поддерживаемых платформ"""
    return [
        {
            "name": "YouTube",
            "domains": ["youtube.com", "youtu.be"],
            "formats": ["mp4", "mp3", "webm"],
            "qualities": ["144", "240", "360", "480", "720", "1080", "1440", "2160"]
        },
        {
            "name": "VK",
            "domains": ["vk.com"],
            "formats": ["mp4"],
            "qualities": ["240", "360", "480", "720"]
        },
        {
            "name": "TikTok",
            "domains": ["tiktok.com"],
            "formats": ["mp4"],
            "qualities": ["360", "480", "720"]
        },
        {
            "name": "Instagram",
            "domains": ["instagram.com"],
            "formats": ["mp4"],
            "qualities": ["480", "720"]
        }
    ]

def format_duration(seconds: int) -> str:
    """Форматировать длительность видео"""
    if not seconds:
        return "0:00"
    
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    else:
        return f"{minutes}:{secs:02d}"
