import json
from app import db
from app.models.user import User


def seed_test_users(app):
    """Создаёт тестовых пользователей для разработки.
    
    Эту функцию и файл можно удалить, когда тестовые пользователи больше не нужны.
    """
    with app.app_context():
        from app.utils.code_runner import load_lessons
        lessons = load_lessons()
        
        test_users = [
            {'username': 'test', 'password': 'test123', 'admin': True},
            {'username': 'alpha', 'password': 'alpha123', 'admin': False},
            {'username': 'beta', 'password': 'beta123', 'admin': False},
            {'username': 'gamma', 'password': 'gamma123', 'admin': False},
        ]
        
        for t in test_users:
            user = User.query.filter_by(username=t['username']).first()
            if user:
                if user.rating_points < 1000:
                    user.rating_points = 1000
                if user.points < 1000:
                    user.points = 1000
                db.session.commit()
                print(f"Баланс пользователя {t['username']} обновлён до 1000")
            else:
                user = User(username=t['username'])
                user.set_password(t['password'])
                user.points = 1000
                user.rating_points = 1000
                has_matching = 1 if 'matching' in lessons.get('1', {}) else 0
                initial_progress = {
                    '1': {
                        'completed': 0,
                        'total': len(lessons['1']['tasks']) + 1 + has_matching,
                        'progress': 0
                    }
                }
                user.lesson_progress = json.dumps(initial_progress)
                db.session.add(user)
                db.session.commit()
                print(f"Создан пользователь: {t['username']} / {t['password']} с 1000 монет и 1000 рейтинга")
        
        # Пользователь со всеми уроками пройденными на 100%
        complete_user = User.query.filter_by(username='sigma').first()
        if not complete_user:
            complete_user = User(username='sigma')
            complete_user.set_password('sigma123')
            complete_user.points = 9999
            complete_user.rating_points = 9999
            all_tasks = []
            progress = {}
            for lid_str, lesson in lessons.items():
                lid = int(lid_str)
                total = len(lesson.get('tasks', {}))
                if lesson.get('quiz'):
                    total += 1
                if lesson.get('matching'):
                    total += 1
                for t in lesson.get('tasks', {}):
                    all_tasks.append(f"lesson{lid}_{t}")
                if lesson.get('quiz'):
                    all_tasks.append(f"lesson{lid}_quiz")
                if lesson.get('matching'):
                    all_tasks.append(f"lesson{lid}_matching")
                progress[lid_str] = {'completed': total, 'total': total, 'progress': 100}
            complete_user.completed_tasks = json.dumps(all_tasks)
            complete_user.lesson_progress = json.dumps(progress)
            db.session.add(complete_user)
            db.session.commit()
            print(f"Создан пользователь: sigma / sigma123 со всеми {len(lessons)} уроками на 100%")
