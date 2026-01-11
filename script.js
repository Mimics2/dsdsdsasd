// ===== KOLESTECH MAIN SCRIPT =====

document.addEventListener('DOMContentLoaded', function() {
    console.log('%c⚡ KOLESTECH 2026 ⚡', 'font-size: 24px; font-weight: bold; color: #00f3ff;');
    console.log('%c🔥 AI автоматизация контента активирована!', 'color: #ff00ff; font-weight: bold;');
    
    // Инициализация всех систем
    initCyberEffects();
    initMobileMenu();
    initAuthSystem();
    initRealtimeStats();
    initModals();
    initNotifications();
    initCharacterInteraction();
});

// ===== КИБЕРПАНК ЭФФЕКТЫ =====
function initCyberEffects() {
    // Создаем плавающие частицы
    createFloatingParticles();
    
    // Создаем потоки данных
    createDataStreams();
    
    // Эффект неонового свечения для заголовков
    const neonElements = document.querySelectorAll('.hero-title, .section-title, .feature-title');
    neonElements.forEach(el => {
        el.addEventListener('mouseenter', function() {
            this.style.textShadow = '0 0 20px #00f3ff, 0 0 40px #00f3ff';
        });
        
        el.addEventListener('mouseleave', function() {
            this.style.textShadow = '';
        });
    });
    
    // Эффект печатающего текста для заголовка
    const heroTitle = document.querySelector('.hero-title');
    if (heroTitle) {
        const originalText = heroTitle.textContent;
        heroTitle.textContent = '';
        
        let i = 0;
        const typeWriter = () => {
            if (i < originalText.length) {
                heroTitle.textContent += originalText.charAt(i);
                i++;
                setTimeout(typeWriter, 50);
            }
        };
        
        setTimeout(typeWriter, 1000);
    }
}

function createFloatingParticles() {
    const particlesContainer = document.querySelector('.floating-particles');
    if (!particlesContainer) return;
    
    // Очищаем существующие частицы
    particlesContainer.innerHTML = '';
    
    // Создаем 20 случайных частиц
    for (let i = 0; i < 20; i++) {
        const particle = document.createElement('div');
        particle.className = 'floating-particle';
        
        const size = Math.random() * 3 + 1;
        const posX = Math.random() * 100;
        const posY = Math.random() * 100;
        const duration = Math.random() * 10 + 10;
        const delay = Math.random() * 5;
        
        const colors = [
            'rgba(0, 243, 255, 0.8)',
            'rgba(255, 0, 255, 0.8)',
            'rgba(0, 255, 136, 0.8)',
            'rgba(255, 221, 0, 0.8)'
        ];
        const color = colors[Math.floor(Math.random() * colors.length)];
        
        particle.style.cssText = `
            position: absolute;
            width: ${size}px;
            height: ${size}px;
            background: ${color};
            border-radius: 50%;
            left: ${posX}%;
            top: ${posY}%;
            pointer-events: none;
            filter: blur(${size / 2}px);
            box-shadow: 0 0 ${size * 2}px ${color};
        `;
        
        // Анимация движения частицы
        particle.animate([
            { 
                transform: 'translate(0, 0)',
                opacity: 0.8 
            },
            { 
                transform: `translate(${Math.random() * 200 - 100}px, ${Math.random() * 200 - 100}px)`,
                opacity: 0 
            }
        ], {
            duration: duration * 1000,
            delay: delay * 1000,
            iterations: Infinity,
            direction: 'alternate',
            easing: 'ease-in-out'
        });
        
        particlesContainer.appendChild(particle);
    }
}

function createDataStreams() {
    const streamsContainer = document.querySelector('.data-streams');
    if (!streamsContainer) return;
    
    // Очищаем существующие потоки
    streamsContainer.innerHTML = '';
    
    // Создаем 5 потоков данных
    for (let i = 0; i < 5; i++) {
        const stream = document.createElement('div');
        stream.className = 'data-stream';
        
        const left = Math.random() * 100;
        const height = Math.random() * 300 + 100;
        const duration = Math.random() * 2 + 2;
        const delay = Math.random() * 2;
        
        stream.style.cssText = `
            position: absolute;
            left: ${left}%;
            width: 2px;
            height: ${height}px;
            background: linear-gradient(to bottom, 
                transparent,
                #00ff88,
                transparent
            );
            pointer-events: none;
            opacity: ${Math.random() * 0.5 + 0.2};
        `;
        
        // Анимация потока данных
        stream.animate([
            { 
                top: '-100%',
                opacity: 0 
            },
            { 
                top: '100%',
                opacity: 0.7 
            }
        ], {
            duration: duration * 1000,
            delay: delay * 1000,
            iterations: Infinity,
            easing: 'linear'
        });
        
        streamsContainer.appendChild(stream);
    }
}

// ===== ВЗАИМОДЕЙСТВИЕ С ПЕРСОНАЖЕМ =====
function initCharacterInteraction() {
    const character = document.getElementById('cyberCharacter');
    if (!character) return;
    
    // При клике на персонажа
    character.style.pointerEvents = 'auto';
    character.style.cursor = 'pointer';
    
    character.addEventListener('click', function() {
        // Анимация приветствия
        const arms = this.querySelectorAll('.character-arm');
        arms.forEach(arm => {
            arm.style.animation = 'waveArm 1s ease-in-out 3';
        });
        
        // Показать сообщение
        showNotification('👋 Привет! Я ваш кибер-помощник!', 'info');
        
        // Сбросить анимацию
        setTimeout(() => {
            arms.forEach(arm => {
                arm.style.animation = '';
            });
        }, 3000);
    });
    
    // Слежение за курсором глазами
    document.addEventListener('mousemove', function(e) {
        const eyes = character.querySelectorAll('.character-eye');
        const rect = character.getBoundingClientRect();
        const centerX = rect.left + rect.width / 2;
        const centerY = rect.top + rect.height / 3;
        
        const angle = Math.atan2(e.clientY - centerY, e.clientX - centerX);
        const distance = Math.min(2, 
            Math.sqrt(
                Math.pow(e.clientX - centerX, 2) + 
                Math.pow(e.clientY - centerY, 2)
            ) / 100
        );
        
        eyes.forEach(eye => {
            const offsetX = Math.cos(angle) * distance;
            const offsetY = Math.sin(angle) * distance;
            eye.style.transform = `translate(${offsetX}px, ${offsetY}px)`;
        });
    });
}

// ===== СИСТЕМА АУТЕНТИФИКАЦИИ =====
function initAuthSystem() {
    // Кнопки авторизации
    document.getElementById('loginBtn')?.addEventListener('click', () => {
        showModal('loginModal');
    });
    
    document.getElementById('registerBtn')?.addEventListener('click', () => {
        showModal('registerModal');
    });
    
    document.getElementById('startFreeBtn')?.addEventListener('click', () => {
        window.location.href = 'html_pages/auth.html?plan=free';
    });
    
    document.getElementById('watchDemoBtn')?.addEventListener('click', () => {
        showNotification('🎬 Демо видео скоро будет доступно!', 'info');
    });
    
    // Форма логина
    const loginForm = document.getElementById('loginForm');
    if (loginForm) {
        loginForm.addEventListener('submit', handleLogin);
    }
    
    // Форма регистрации
    const registerForm = document.getElementById('registerForm');
    if (registerForm) {
        registerForm.addEventListener('submit', handleRegister);
    }
}

async function handleLogin(e) {
    e.preventDefault();
    playSound('click');
    
    const email = document.getElementById('loginEmail').value;
    const password = document.getElementById('loginPassword').value;
    
    // Показываем индикатор загрузки
    const submitBtn = e.target.querySelector('button[type="submit"]');
    const originalText = submitBtn.innerHTML;
    submitBtn.innerHTML = '<div class="spinner"></div> Вход...';
    submitBtn.disabled = true;
    
    // Имитация API запроса
    await new Promise(resolve => setTimeout(resolve, 1500));
    
    // В MVP сохраняем в localStorage
    const user = {
        id: Date.now(),
        email: email,
        name: email.split('@')[0],
        plan: 'free',
        posts: Math.floor(Math.random() * 10),
        videos: Math.floor(Math.random() * 5),
        aiRequests: 3,
        registeredAt: new Date().toISOString()
    };
    
    localStorage.setItem('kolesTechUser', JSON.stringify(user));
    localStorage.setItem('kolesTechToken', 'cyber-token-' + Date.now());
    
    // Восстанавливаем кнопку
    submitBtn.innerHTML = originalText;
    submitBtn.disabled = false;
    
    // Успех
    showNotification('🚀 Успешный вход! Добро пожаловать!', 'success');
    hideAllModals();
    
    // Перенаправляем в кабинет
    setTimeout(() => {
        window.location.href = 'html_pages/dashboard.html';
    }, 1000);
}

async function handleRegister(e) {
    e.preventDefault();
    playSound('click');
    
    const name = document.getElementById('regName').value;
    const email = document.getElementById('regEmail').value;
    const password = document.getElementById('regPassword').value;
    const telegram = document.getElementById('regTelegram').value;
    
    // Валидация
    if (!name || !email || !password || !telegram) {
        showNotification('⚠️ Заполните все поля!', 'error');
        return;
    }
    
    // Показываем индикатор загрузки
    const submitBtn = e.target.querySelector('button[type="submit"]');
    const originalText = submitBtn.innerHTML;
    submitBtn.innerHTML = '<div class="spinner"></div> Регистрация...';
    submitBtn.disabled = true;
    
    // Имитация API запроса
    await new Promise(resolve => setTimeout(resolve, 2000));
    
    // Сохраняем пользователя
    const user = {
        id: Date.now(),
        name: name,
        email: email,
        telegram: telegram,
        plan: 'free',
        posts: 0,
        videos: 0,
        aiRequests: 3,
        registeredAt: new Date().toISOString(),
        emailVerified: false
    };
    
    localStorage.setItem('kolesTechUser', JSON.stringify(user));
    localStorage.setItem('kolesTechToken', 'cyber-token-' + Date.now());
    
    // Восстанавливаем кнопку
    submitBtn.innerHTML = originalText;
    submitBtn.disabled = false;
    
    // Успех
    showNotification('🎉 Регистрация успешна! Проверьте email для подтверждения.', 'success');
    hideAllModals();
    animateCounter('liveUsers', Math.floor(Math.random() * 50) + 300, '+');
    
    // Перенаправляем в кабинет
    setTimeout(() => {
        window.location.href = 'html_pages/dashboard.html';
    }, 1500);
}

// ===== СТАТИСТИКА В РЕАЛЬНОМ ВРЕМЕНИ =====
function initRealtimeStats() {
    // Анимируем счетчики при загрузке
    setTimeout(() => {
        animateCounter('liveUsers', Math.floor(Math.random() * 100) + 200);
        animateCounter('totalPosts', Math.floor(Math.random() * 5000) + 8000);
        animateCounter('videosDownloaded', Math.floor(Math.random() * 1000) + 1000);
    }, 1000);
    
    // Обновляем статистику каждые 30 секунд
    setInterval(() => {
        updateLiveStats();
    }, 30000);
}

function updateLiveStats() {
    // Увеличиваем счетчики
    const usersElement = document.getElementById('liveUsers');
    const postsElement = document.getElementById('totalPosts');
    const videosElement = document.getElementById('videosDownloaded');
    
    if (usersElement) {
        const current = parseInt(usersElement.textContent) || 247;
        const increment = Math.floor(Math.random() * 5) + 1;
        animateCounter('liveUsers', current + increment);
    }
    
    if (postsElement) {
        const current = parseInt(postsElement.textContent) || 8452;
        const increment = Math.floor(Math.random() * 20) + 5;
        animateCounter('totalPosts', current + increment);
    }
    
    if (videosElement) {
        const current = parseInt(videosElement.textContent) || 1237;
        const increment = Math.floor(Math.random() * 10) + 1;
        animateCounter('videosDownloaded', current + increment);
    }
}

function animateCounter(elementId, target, suffix = '') {
    const element = document.getElementById(elementId);
    if (!element) return;
    
    const current = parseInt(element.textContent) || 0;
    if (current === target) return;
    
    const duration = 1500;
    const increment = (target - current) / (duration / 16);
    let startTime = null;
    
    function updateCounter(timestamp) {
        if (!startTime) startTime = timestamp;
        const elapsed = timestamp - startTime;
        const progress = Math.min(elapsed / duration, 1);
        
        const value = Math.floor(current + (target - current) * progress);
        element.textContent = value + suffix;
        
        if (progress < 1) {
            requestAnimationFrame(updateCounter);
        } else {
            element.textContent = target + suffix;
        }
    }
    
    requestAnimationFrame(updateCounter);
}

// ===== МОДАЛЬНЫЕ ОКНА =====
function initModals() {
    // Закрытие модалок
    document.querySelectorAll('.modal-close').forEach(btn => {
        btn.addEventListener('click', hideAllModals);
    });
    
    // Закрытие при клике вне окна
    document.querySelectorAll('.modal').forEach(modal => {
        modal.addEventListener('click', (e) => {
            if (e.target === modal) {
                hideAllModals();
            }
        });
    });
    
    // Закрытие по ESC
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            hideAllModals();
        }
    });
}

function showModal(modalId) {
    hideAllModals();
    
    // Создаем оверлей
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay active';
    overlay.id = 'modalOverlay';
    document.body.appendChild(overlay);
    
    // Создаем содержимое модалки
    const modal = document.getElementById(modalId);
    if (!modal) return;
    
    if (modalId === 'loginModal') {
        modal.innerHTML = `
            <div class="modal-content">
                <button class="modal-close">&times;</button>
                <h2>Вход в KolesTech</h2>
                <form id="loginForm">
                    <div class="form-group">
                        <label for="loginEmail">Email</label>
                        <input type="email" id="loginEmail" required placeholder="ваш@email.com">
                    </div>
                    <div class="form-group">
                        <label for="loginPassword">Пароль</label>
                        <input type="password" id="loginPassword" required placeholder="••••••••">
                    </div>
                    <button type="submit" class="btn btn-primary btn-block">Войти</button>
                </form>
                <p class="modal-footer">
                    Нет аккаунта? 
                    <a href="#" onclick="switchToRegister()">Зарегистрироваться</a>
                </p>
            </div>
        `;
        
        // Перепривязываем события
        document.getElementById('loginForm').addEventListener('submit', handleLogin);
    } 
    else if (modalId === 'registerModal') {
        modal.innerHTML = `
            <div class="modal-content">
                <button class="modal-close">&times;</button>
                <h2>Регистрация</h2>
                <form id="registerForm">
                    <div class="form-group">
                        <label for="regName">Имя</label>
                        <input type="text" id="regName" required placeholder="Ваше имя">
                    </div>
                    <div class="form-group">
                        <label for="regEmail">Email</label>
                        <input type="email" id="regEmail" required placeholder="ваш@email.com">
                    </div>
                    <div class="form-group">
                        <label for="regPassword">Пароль</label>
                        <input type="password" id="regPassword" required placeholder="••••••••">
                    </div>
                    <div class="form-group">
                        <label for="regTelegram">Telegram username</label>
                        <input type="text" id="regTelegram" required placeholder="@username">
                    </div>
                    <button type="submit" class="btn btn-primary btn-block">Создать аккаунт</button>
                </form>
                <p class="modal-footer">
                    Уже есть аккаунт? 
                    <a href="#" onclick="switchToLogin()">Войти</a>
                </p>
            </div>
        `;
        
        document.getElementById('registerForm').addEventListener('submit', handleRegister);
    }
    
    modal.classList.add('active');
    document.body.style.overflow = 'hidden';
    
    // Закрытие по клику на оверлей
    overlay.addEventListener('click', hideAllModals);
}

function hideAllModals() {
    document.querySelectorAll('.modal').forEach(modal => {
        modal.classList.remove('active');
    });
    
    const overlay = document.getElementById('modalOverlay');
    if (overlay) {
        overlay.remove();
    }
    
    document.body.style.overflow = '';
}

function switchToRegister() {
    hideAllModals();
    setTimeout(() => showModal('registerModal'), 300);
}

function switchToLogin() {
    hideAllModals();
    setTimeout(() => showModal('loginModal'), 300);
}

// ===== УВЕДОМЛЕНИЯ =====
function initNotifications() {
    window.showNotification = showNotification;
}

function showNotification(message, type = 'info') {
    const container = document.getElementById('notifications');
    if (!container) return;
    
    const notification = document.createElement('div');
    notification.className = `notification ${type}`;
    notification.innerHTML = `
        <i class="fas fa-${getNotificationIcon(type)}"></i>
        <span>${message}</span>
    `;
    
    container.appendChild(notification);
    
    // Автоматическое скрытие через 5 секунд
    setTimeout(() => {
        notification.style.animation = 'notificationSlideOut 0.3s ease';
        setTimeout(() => {
            if (notification.parentNode) {
                notification.parentNode.removeChild(notification);
            }
        }, 300);
    }, 5000);
    
    // Закрытие по клику
    notification.addEventListener('click', () => {
        notification.style.animation = 'notificationSlideOut 0.3s ease';
        setTimeout(() => {
            if (notification.parentNode) {
                notification.parentNode.removeChild(notification);
            }
        }, 300);
    });
    
    // Ограничение количества уведомлений
    if (container.children.length > 3) {
        container.removeChild(container.children[0]);
    }
}

function getNotificationIcon(type) {
    switch(type) {
        case 'success': return 'check-circle';
        case 'error': return 'exclamation-circle';
        case 'info': return 'info-circle';
        default: return 'bell';
    }
}

// ===== МОБИЛЬНОЕ МЕНЮ =====
function initMobileMenu() {
    const menuBtn = document.getElementById('mobileMenuBtn');
    const nav = document.querySelector('.main-nav');
    
    if (!menuBtn || !nav) return;
    
    menuBtn.addEventListener('click', () => {
        menuBtn.classList.toggle('active');
        nav.classList.toggle('active');
        document.body.style.overflow = nav.classList.contains('active') ? 'hidden' : '';
        playSound('click');
    });
    
    // Закрытие при клике на ссылку
    document.querySelectorAll('.nav-link').forEach(link => {
        link.addEventListener('click', () => {
            menuBtn.classList.remove('active');
            nav.classList.remove('active');
            document.body.style.overflow = '';
            playSound('click');
        });
    });
}

// ===== ЗВУКОВЫЕ ЭФФЕКТЫ =====
function playSound(type) {
    // В реальном проекте здесь будут настоящие звуковые файлы
    console.log(`🔊 Проигрываем звук: ${type}`);
    
    try {
        const audioContext = new (window.AudioContext || window.webkitAudioContext)();
        const oscillator = audioContext.createOscillator();
        const gainNode = audioContext.createGain();
        
        oscillator.connect(gainNode);
        gainNode.connect(audioContext.destination);
        
        switch(type) {
            case 'click':
                oscillator.frequency.setValueAtTime(800, audioContext.currentTime);
                break;
            case 'success':
                oscillator.frequency.setValueAtTime(1200, audioContext.currentTime);
                break;
            case 'error':
                oscillator.frequency.setValueAtTime(400, audioContext.currentTime);
                break;
        }
        
        gainNode.gain.setValueAtTime(0.1, audioContext.currentTime);
        gainNode.gain.exponentialRampToValueAtTime(0.01, audioContext.currentTime + 0.1);
        
        oscillator.start();
        oscillator.stop(audioContext.currentTime + 0.1);
        
    } catch (error) {
        console.log('🔇 Звук недоступен');
    }
}

// ===== ГЛОБАЛЬНЫЙ API =====
window.KolesTech = {
    version: '2026.1.0',
    
    // Пользовательские функции
    showNotification: showNotification,
    playSound: playSound,
    animateCounter: animateCounter,
    
    // Симуляция API
    simulateAPI: async function(endpoint, data = {}) {
        console.log(`🌐 API Call: ${endpoint}`, data);
        
        // Показываем индикатор загрузки
        showNotification('⌛ Загрузка данных...', 'info');
        
        return new Promise(resolve => {
            setTimeout(() => {
                const responses = {
                    '/auth/verify': { success: true, verified: true },
                    '/user/profile': { 
                        success: true, 
                        user: data 
                    },
                    '/tools/download': { 
                        success: true, 
                        url: 'https://download.example.com/file.mp4',
                        size: '15.2 MB'
                    },
                    '/ai/generate': {
                        success: true,
                        text: 'Сгенерированный AI текст...',
                        tokens: 150
                    }
                };
                
                resolve(responses[endpoint] || { success: true });
            }, 1000 + Math.random() * 1000);
        });
    },
    
    // Тестовые данные
    generateTestData: function() {
        const testUser = {
            id: 999,
            name: 'Тестовый Пользователь',
            email: 'test@koles-tech.ru',
            plan: 'pro',
            posts: 42,
            videos: 15,
            aiRequests: 20
        };
        
        localStorage.setItem('kolesTechUser', JSON.stringify(testUser));
        showNotification('🧪 Тестовые данные загружены!', 'success');
        
        // Обновляем статистику
        if (window.location.pathname.includes('dashboard')) {
            window.location.reload();
        }
    },
    
    // Очистка данных
    clearData: function() {
        if (confirm('Очистить все данные?')) {
            localStorage.clear();
            showNotification('🗑️ Данные очищены', 'info');
            setTimeout(() => location.reload(), 1000);
        }
    }
};

// ===== ОБРАБОТКА ОШИБОК =====
window.addEventListener('error', function(e) {
    console.error('💥 Ошибка:', e.error);
    KolesTech.showNotification('💥 Ошибка: ' + (e.error?.message || 'Неизвестная ошибка'), 'error');
});

window.addEventListener('unhandledrejection', function(e) {
    console.error('💥 Необработанный Promise:', e.reason);
    KolesTech.showNotification('💥 Ошибка Promise: ' + (e.reason?.message || 'Неизвестная ошибка'), 'error');
});

// ===== ИНИЦИАЛИЗАЦИЯ ПРИ ЗАГРУЗКЕ =====
window.addEventListener('load', () => {
    console.log('%c🔥 KOLESTECH MVP ГОТОВ К РАБОТЕ 🔥', 'font-size: 18px; color: #ff00ff;');
    console.log('%c🚀 Используйте window.KolesTech для доступа к API', 'color: #00f3ff;');
    
    // Проверяем авторизацию
    const user = localStorage.getItem('kolesTechUser');
    if (user) {
        console.log('👤 Пользователь авторизован:', JSON.parse(user));
    }
});
