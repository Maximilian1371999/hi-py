from flask import Blueprint, render_template, request, jsonify, redirect, url_for
from flask_login import login_required, current_user  # важно
from app import db
from app.utils.code_runner import load_lessons

lessons_bp = Blueprint('lessons', __name__)
LESSONS = load_lessons()

@lessons_bp.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('lessons.lesson', lesson_id=1))
    return render_template('login.html')

@lessons_bp.route('/lesson/<int:lesson_id>')
def lesson(lesson_id):
    lesson_str = str(lesson_id)
    lessons = load_lessons()
    if lesson_str not in lessons:
        return redirect(url_for('lessons.lesson', lesson_id=1))
    lesson_data = lessons[lesson_str]

    if lesson_str != '1' and current_user.is_authenticated:
        if not current_user.has_purchased_lesson(lesson_str):
            return render_template('lesson_purchase.html',
                lesson_id=lesson_id,
                lesson_title=lesson_data['title'],
                difficulty=lesson_data['difficulty'],
                episode=lesson_data['episode'],
                price=lesson_data.get('price', 50),
                user_points=current_user.points)

    if current_user.is_authenticated:
        current_user.update_lesson_progress()
        from app import db
        db.session.commit()

    return render_template('lesson_base.html',
        lesson_id=lesson_id,
        lesson_title=lesson_data['title'],
        difficulty=lesson_data['difficulty'],
        episode=lesson_data['episode'],
        total_lessons=len(LESSONS),
        lesson_data=lesson_data)

@lessons_bp.route('/api/lesson/<int:lesson_id>')
def get_lesson_api(lesson_id):
    from app.utils.code_runner import invalidate_lessons_cache
    invalidate_lessons_cache()
    lessons = load_lessons()
    lesson_str = str(lesson_id)
    if lesson_str in lessons:
        return jsonify({'success': True, 'lesson': lessons[lesson_str]})
    return jsonify({'success': False, 'error': 'Урок не найден'})

@lessons_bp.route('/api/terms')
def get_terms():
    import os, json as json_module
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    terms_path = os.path.join(base_dir, 'terms.json')
    if os.path.exists(terms_path):
        with open(terms_path, 'r', encoding='utf-8') as f:
            return jsonify({'success': True, 'terms': json_module.load(f)})
    return jsonify({'success': False, 'error': 'Файл terms.json не найден'})