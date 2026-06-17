import json
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models.user import User
from app.utils.achievement_runner import (
    load_achievements, save_achievements, get_user_achievements,
    invalidate_achievement_cache
)

achievements_bp = Blueprint('achievements', __name__)


def is_admin():
    return current_user.is_authenticated and current_user.username == 'test'


@achievements_bp.route('/api/achievements', methods=['GET'])
@login_required
def list_achievements():
    user_id = request.args.get('user_id', type=int)
    user = User.query.get(user_id) if user_id else current_user
    if not user:
        return jsonify({'success': False, 'error': 'Пользователь не найден'})
    return jsonify({'success': True, 'achievements': get_user_achievements(user)})


@achievements_bp.route('/api/achievements/claim', methods=['POST'])
@login_required
def claim_achievement():
    data = request.get_json()
    ach_id = data.get('achievement_id')
    user_achievements = current_user.get_achievements_dict()
    if ach_id in user_achievements and user_achievements[ach_id].get('claimed'):
        return jsonify({'success': False, 'error': 'Награда уже получена'})
    all_ach = get_user_achievements(current_user)
    target = next((a for a in all_ach if a['id'] == ach_id and a['status'] == 'unlocked'), None)
    if not target:
        return jsonify({'success': False, 'error': 'Достижение ещё не открыто'})
    current_user.claim_achievement(ach_id)
    current_user.points += target['reward']
    db.session.commit()
    return jsonify({'success': True, 'reward': target['reward'], 'points': current_user.points})


@achievements_bp.route('/api/achievements/update', methods=['POST'])
@login_required
def update_achievement():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    ach_id = data.get('id')
    ach_data = load_achievements()
    for ach in ach_data['achievements']:
        if ach['id'] == ach_id:
            ach['title'] = data.get('title', ach['title'])
            ach['description'] = data.get('description', ach['description'])
            ach['icon'] = data.get('icon', ach['icon'])
            ach['reward'] = data.get('reward', ach['reward'])
            if 'condition' in data:
                ach['condition'] = data['condition']
            save_achievements(ach_data)
            invalidate_achievement_cache()
            return jsonify({'success': True})
    return jsonify({'success': False, 'error': 'Достижение не найдено'})


@achievements_bp.route('/api/achievements/add', methods=['POST'])
@login_required
def add_achievement():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    ach_data = load_achievements()
    new_id = data.get('id', 'new_achievement')
    existing_ids = {a['id'] for a in ach_data['achievements']}
    i = 1
    while new_id in existing_ids:
        i += 1
        new_id = f'{new_id}{i}'
    ach_data['achievements'].append({
        'id': new_id,
        'title': data.get('title', 'Новое достижение'),
        'description': data.get('description', ''),
        'icon': data.get('icon', 'fas fa-star'),
        'condition': data.get('condition', {'type': 'tasks_done', 'value': 1}),
        'reward': data.get('reward', 50)
    })
    save_achievements(ach_data)
    invalidate_achievement_cache()
    return jsonify({'success': True, 'achievement_id': new_id})


@achievements_bp.route('/api/achievements/delete', methods=['POST'])
@login_required
def delete_achievement():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    ach_id = data.get('achievement_id')
    ach_data = load_achievements()
    ach_data['achievements'] = [a for a in ach_data['achievements'] if a['id'] != ach_id]
    save_achievements(ach_data)
    invalidate_achievement_cache()
    return jsonify({'success': True})
