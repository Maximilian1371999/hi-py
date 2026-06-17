console.log("Hi-Py platform loaded");

// Общие функции для всех страниц
function formatDate(date) {
    return date.toLocaleDateString('ru-RU');
}

function getRandomInt(min, max) {
    return Math.floor(Math.random() * (max - min + 1)) + min;
}

// Анимация появления элементов
function animateOnScroll() {
    const elements = document.querySelectorAll('.lesson-section');
    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.style.opacity = '1';
                entry.target.style.transform = 'translateY(0)';
            }
        });
    }, { threshold: 0.1 });

    elements.forEach(el => {
        el.style.opacity = '0';
        el.style.transform = 'translateY(20px)';
        el.style.transition = 'opacity 0.5s ease, transform 0.5s ease';
        observer.observe(el);
    });
}

// Инициализация при загрузке
document.addEventListener('DOMContentLoaded', function() {
    animateOnScroll();

    // Обработка ссылок меню
    document.querySelectorAll('.menu-item').forEach(item => {
        item.addEventListener('click', function(e) {
            if (this.href && this.href !== '#') {
                e.preventDefault();
                window.location.href = this.href;
            }
        });
    });
});

document.querySelectorAll('.menu-title').forEach(title => {
    title.addEventListener('click', (e) => {
        e.stopPropagation();
        const sectionId = title.getAttribute('data-section');
        const itemsContainer = document.getElementById(sectionId);
        if (itemsContainer) {
            itemsContainer.classList.toggle('collapsed');
            title.classList.toggle('collapsed');
        }
    });
});