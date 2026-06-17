# app/__init__.py
import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_socketio import SocketIO
import json

db = SQLAlchemy()
login_manager = LoginManager()
socketio = SocketIO()
login_manager.login_view = 'auth.login_page'
login_manager.login_message = 'Для доступа к этой странице необходимо войти в систему'

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'hi-py-secret-key-2024'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///database.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    socketio.init_app(app, cors_allowed_origins="*")

    # user_loader должен быть зарегистрирован после init_app
    @login_manager.user_loader
    def load_user(user_id):
        from app.models.user import User
        return User.query.get(int(user_id))

    # Импортируем модели (для регистрации в SQLAlchemy)
    from app.models.user import User  # noqa
    from app.models.comment import Comment, CommentReaction, LessonChatMessage, ChatMessageReaction, ChatMessageReport  # noqa

    # Импортируем blueprints
    from app.routes.auth import auth_bp
    from app.routes.lessons import lessons_bp
    from app.routes.code_execution import code_bp
    from app.routes.api_progress import api_bp
    from app.routes.social import social_bp
    from app.routes.olympiad import olympiad_bp
    from app.routes.raids import raids_bp
    from app.routes.achievements import achievements_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(lessons_bp)
    app.register_blueprint(code_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(social_bp)
    app.register_blueprint(olympiad_bp)
    app.register_blueprint(raids_bp)
    app.register_blueprint(achievements_bp)

    # Создание таблиц и тестового пользователя
    with app.app_context():
        db.create_all()

        # Добавляем колонку avatar, если её нет (для совместимости со старой БД)
        from sqlalchemy import inspect, text
        inspector = inspect(db.engine)
        columns = [c['name'] for c in inspector.get_columns('user')]
        if 'avatar' not in columns:
            with db.engine.connect() as conn:
                conn.execute(text('ALTER TABLE user ADD COLUMN avatar VARCHAR(200)'))
                conn.commit()
            print("Добавлена колонка avatar в таблицу user")
        # Миграция для новых колонок социальной системы
        new_columns = {
            'friends': 'TEXT DEFAULT \'[]\'',
            'friend_requests_received': 'TEXT DEFAULT \'[]\'',
            'friend_requests_sent': 'TEXT DEFAULT \'[]\'',
            'rating_points': 'INTEGER DEFAULT 0',
            'daily_streak': 'INTEGER DEFAULT 0',
            'last_login_date': 'VARCHAR(10) DEFAULT \'\'',
            'quiz_attempts': 'TEXT DEFAULT \'{}\'',
            'purchased_hints': 'TEXT DEFAULT \'[]\'',
            'olympiad_solved': 'TEXT DEFAULT \'{}\'',
            'olympiad_attempts': 'TEXT DEFAULT \'{}\'',
            'olympiad_solutions': 'TEXT DEFAULT \'{}\'',
        }
        for col_name, col_type in new_columns.items():
            if col_name not in columns:
                with db.engine.connect() as conn:
                    conn.execute(text(f'ALTER TABLE user ADD COLUMN {col_name} {col_type}'))
                    conn.commit()
                print(f"Добавлена колонка {col_name} в таблицу user")

        # Миграция для таблицы comments
        inspector = inspect(db.engine)
        tables = inspector.get_table_names()
        if 'comment' not in tables or 'comment_reaction' not in tables:
            db.create_all()
            print("Создана таблица comment / comment_reaction")

        # Миграция для рейдов
        for col_name in ('raid_solved', 'raid_attempts'):
            if col_name not in columns:
                with db.engine.connect() as conn:
                    conn.execute(text(f'ALTER TABLE user ADD COLUMN {col_name} TEXT DEFAULT \'{{}}\''))
                    conn.commit()
                print(f"Добавлена колонка {col_name} в таблицу user")

        if 'achievements' not in columns:
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE user ADD COLUMN achievements TEXT DEFAULT '{}'"))
                conn.commit()
            print("Добавлена колонка achievements в таблицу user")

        db.create_all()

        # Создание тестовых пользователей (удалить seed_users.py когда не нужно)
        from app.utils.seed_users import seed_test_users
        seed_test_users(app)

    return app