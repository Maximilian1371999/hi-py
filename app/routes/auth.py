# app/routes/auth.py
from flask import Blueprint, render_template, request, jsonify, redirect, url_for
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.models.user import User
import json

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login')
def login_page():
    if current_user.is_authenticated:
        return redirect(url_for('lessons.lesson', lesson_id=1))
    return render_template('login.html')

@auth_bp.route('/api/login', methods=['POST'])
def login_api():
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            return jsonify({'success': True, 'username': user.username, 'points': user.points, 'message': 'Вход выполнен успешно'})
        return jsonify({'success': False, 'error': 'Неверное имя пользователя или пароль'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@auth_bp.route('/register')
def register_page():
    if current_user.is_authenticated:
        return redirect(url_for('lessons.lesson', lesson_id=1))
    return render_template('register.html')

@auth_bp.route('/api/register', methods=['POST'])
def register_api():
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '')
        if not username or not password:
            return jsonify({'success': False, 'error': 'Заполните все поля'})
        if len(username) < 3:
            return jsonify({'success': False, 'error': 'Имя пользователя должно содержать минимум 3 символа'})
        if len(password) < 6:
            return jsonify({'success': False, 'error': 'Пароль должен содержать минимум 6 символов'})
        if User.query.filter_by(username=username).first():
            return jsonify({'success': False, 'error': 'Пользователь с таким именем уже существует'})

        user = User(username=username)
        user.set_password(password)
        from app.utils.code_runner import load_lessons
        lessons = load_lessons()
        has_matching = 1 if 'matching' in lessons.get('1', {}) else 0
        initial_progress = {'1': {'completed': 0, 'total': len(lessons['1']['tasks']) + 1 + has_matching, 'progress': 0}}
        user.lesson_progress = json.dumps(initial_progress)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        return jsonify({'success': True, 'username': user.username, 'points': user.points, 'message': 'Регистрация успешна! Вам начислено 10 баллов'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@auth_bp.route('/api/logout', methods=['POST'])
@login_required
def logout_api():
    logout_user()
    return jsonify({'success': True, 'message': 'Вы вышли из системы'})