import json, os
from flask import Blueprint, request, jsonify, render_template
from flask_login import login_required, current_user
from app import db
from app.utils.code_runner import load_olymp, run_olymp_tests, invalidate_olymp_cache

olympiad_bp = Blueprint('olympiad', __name__)

def get_olymp():
    return load_olymp()

def save_olymp(data):
    with open('olymp.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    invalidate_olymp_cache()

def is_admin():
    return current_user.is_authenticated and current_user.username == 'test'

@olympiad_bp.route('/olymp')
@login_required
def olymp_page():
    if current_user.rating_points < 500:
        return render_template('olymp.html', locked=True, rating_needed=500 - current_user.rating_points)
    return render_template('olymp.html', locked=False)

@olympiad_bp.route('/api/olymp/tasks', methods=['GET'])
@login_required
def get_tasks():
    data = get_olymp()
    solved = current_user.get_olymp_solved()
    total_tasks = len(data['tasks'])
    completed_count = len(solved)
    tasks_out = []
    for task in data['tasks']:
        t = dict(task)
        tid = task['id']
        t['solved'] = tid in solved
        t['solved_info'] = solved.get(tid)
        t['saved_code'] = current_user.get_olymp_solution(tid) if t['solved'] else None
        tasks_out.append(t)
    users_total = db.session.execute(db.text('SELECT COUNT(*) FROM "user"')).scalar()
    stats = {}
    all_users = db.session.execute(db.text('SELECT olympiad_solved FROM "user"')).fetchall()
    for row in all_users:
        try:
            u_solved = json.loads(row[0]) if row[0] else {}
        except:
            u_solved = {}
        for tid in u_solved:
            stats[tid] = stats.get(tid, 0) + 1
    for task in tasks_out:
        tid = task['id']
        solved_count = stats.get(tid, 0)
        task['global_percent'] = round((solved_count / users_total) * 100) if users_total > 0 else 0
    return jsonify({
        'success': True,
        'categories': data['categories'],
        'tasks': tasks_out,
        'completed': completed_count,
        'total': total_tasks,
        'progress': round((completed_count / total_tasks) * 100) if total_tasks > 0 else 0,
        'is_admin': is_admin()
    })

@olympiad_bp.route('/api/olymp/submit', methods=['POST'])
@login_required
def submit_task():
    try:
        data = request.get_json()
        task_id = data.get('task_id')
        code = data.get('code', '')
        olymp_data = get_olymp()
        task = None
        for t in olymp_data['tasks']:
            if t['id'] == task_id:
                task = t
                break
        if not task:
            return jsonify({'success': False, 'error': 'Задача не найдена'})
        solved = current_user.get_olymp_solved()
        already_solved = task_id in solved
        if not already_solved:
            if current_user.points < 1:
                return jsonify({'success': False, 'error': 'Недостаточно монет для отправки. Нужна 1 🪙.'})
            current_user.points -= 1
        current_user.increment_olymp_attempt(task_id)
        db.session.commit()
        result = run_olymp_tests(task['tests'], code)
        if result['all_passed']:
            total_attempts = current_user.get_olymp_attempts().get(task_id, 1)
            first_time = current_user.mark_olymp_solved(task_id, total_attempts, code)
            coins_earned = task['coins'] if first_time else 0
            rating_earned = task['points'] if first_time else 0
            if first_time:
                current_user.points += task['coins']
                current_user.rating_points += task['points']
            db.session.commit()
            first_try = total_attempts == 1
            parts = ["Задача решена!"]
            if first_try:
                parts.append("С первого раза! 🏆")
            else:
                parts.append(f"Попыток: {total_attempts}")
            if first_time:
                parts.append(f"Получено: +{coins_earned} 🪙, +{rating_earned} ⭐ рейтинга")
            return jsonify({
                'success': True,
                'all_passed': True,
                'results': result['results'],
                'points': current_user.points,
                'rating': current_user.rating_points,
                'first_try': first_try,
                'attempts': total_attempts,
                'coins_earned': coins_earned,
                'rating_earned': rating_earned,
                'message': '. '.join(parts)
            })
        else:
            db.session.commit()
            return jsonify({
                'success': True,
                'all_passed': False,
                'results': result['results'],
                'points': current_user.points,
                'rating': current_user.rating_points,
                'message': 'Некоторые тесты не пройдены. Попробуйте ещё раз!'
            })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

# ---- Admin endpoints ----

@olympiad_bp.route('/api/olymp/update_task', methods=['POST'])
@login_required
def update_task():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    try:
        data = request.get_json()
        task_id = data.get('task_id')
        olymp = get_olymp()
        for i, t in enumerate(olymp['tasks']):
            if t['id'] == task_id:
                for key in ('title', 'category', 'difficulty', 'points', 'coins', 'requirements', 'code_start', 'tests'):
                    if key in data:
                        olymp['tasks'][i][key] = data[key]
                save_olymp(olymp)
                return jsonify({'success': True})
        return jsonify({'success': False, 'error': 'Задача не найдена'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@olympiad_bp.route('/api/olymp/add_task', methods=['POST'])
@login_required
def add_task():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    try:
        data = request.get_json()
        olymp = get_olymp()
        new_id = f"olymp{len(olymp['tasks']) + 1}"
        used_ids = {t['id'] for t in olymp['tasks']}
        while new_id in used_ids:
            new_id = f"olymp{int(new_id[5:]) + 1}"
        task = {
            'id': new_id,
            'category': data.get('category', 'computation'),
            'title': data.get('title', 'Новая задача'),
            'difficulty': data.get('difficulty', 'easy'),
            'points': int(data.get('points', 10)),
            'coins': int(data.get('coins', 5)),
            'requirements': data.get('requirements', ['Условие задачи']),
            'code_start': data.get('code_start', '# Напишите решение\n'),
            'tests': data.get('tests', [{'inputs': [''], 'expected_output': ''}])
        }
        olymp['tasks'].append(task)
        save_olymp(olymp)
        return jsonify({'success': True, 'task_id': new_id})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@olympiad_bp.route('/api/olymp/delete_task', methods=['POST'])
@login_required
def delete_task():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    try:
        data = request.get_json()
        task_id = data.get('task_id')
        olymp = get_olymp()
        olymp['tasks'] = [t for t in olymp['tasks'] if t['id'] != task_id]
        save_olymp(olymp)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@olympiad_bp.route('/api/olymp/update_categories', methods=['POST'])
@login_required
def update_categories():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    try:
        data = request.get_json()
        olymp = get_olymp()
        if 'categories' in data:
            olymp['categories'] = data['categories']
            save_olymp(olymp)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
