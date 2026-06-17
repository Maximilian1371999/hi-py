import json
from flask import Blueprint, request, jsonify, render_template
from flask_login import login_required, current_user
from app import db, socketio
from app.models.user import User, RaidRoom, RaidParticipant, RaidInvitation
from app.utils.raid_runner import load_raids, save_raids, run_raid_tests
from datetime import datetime
from flask_socketio import join_room, leave_room, emit

raids_bp = Blueprint('raids', __name__)

def is_admin():
    return current_user.is_authenticated and current_user.username == 'test'

@raids_bp.route('/raids')
@login_required
def raids_page():
    if current_user.rating_points < 1000:
        return render_template('raids.html', locked=True, rating_needed=1000 - current_user.rating_points)
    return render_template('raids.html', locked=False)

@raids_bp.route('/raids/<int:room_id>')
@login_required
def raid_room_page(room_id):
    if current_user.rating_points < 1000:
        return render_template('raids.html', locked=True, rating_needed=1000 - current_user.rating_points)
    room = RaidRoom.query.get(room_id)
    if not room:
        return render_template('raids.html', locked=True, error='Комната не найдена')
    is_participant = RaidParticipant.query.filter_by(room_id=room_id, user_id=current_user.id).first() is not None
    return render_template('raid_room.html', room=room, is_participant=is_participant)

@raids_bp.route('/api/raids/tasks', methods=['GET'])
@login_required
def get_raid_tasks():
    data = load_raids()
    solved = current_user.get_raid_solved()
    total = len(data['raids'])
    completed = len(solved)
    tasks_out = []
    participations = RaidParticipant.query.filter_by(user_id=current_user.id).all()
    active_room_ids = {p.room_id for p in participations}
    active_rooms = RaidRoom.query.filter(
        RaidRoom.id.in_(active_room_ids),
        RaidRoom.status.in_(['waiting', 'in_progress'])
    ).all()
    active_by_raid = {}
    for room in active_rooms:
        active_by_raid[room.raid_id] = room.id
    for task in data['raids']:
        t = dict(task)
        tid = task['id']
        t['solved'] = tid in solved
        t['solved_info'] = solved.get(tid)
        t['active_room_id'] = active_by_raid.get(tid)
        tasks_out.append(t)
    return jsonify({
        'success': True,
        'tasks': tasks_out,
        'completed': completed,
        'total': total,
        'progress': round((completed / total) * 100) if total > 0 else 0,
        'is_admin': is_admin()
    })

@raids_bp.route('/api/raids/create_room', methods=['POST'])
@login_required
def create_room():
    if current_user.rating_points < 1000:
        return jsonify({'success': False, 'error': 'Недостаточно рейтинга'})
    data = request.get_json()
    raid_id = data.get('raid_id')
    invite_ids = data.get('invite_ids', [])
    raids_data = load_raids()
    task = next((t for t in raids_data['raids'] if t['id'] == raid_id), None)
    if not task:
        return jsonify({'success': False, 'error': 'Задача не найдена'})
    room = RaidRoom(raid_id=raid_id, owner_id=current_user.id, code=task.get('code_start', ''), status='waiting')
    db.session.add(room)
    db.session.flush()
    participant = RaidParticipant(room_id=room.id, user_id=current_user.id)
    db.session.add(participant)
    for uid in invite_ids:
        if uid == current_user.id:
            continue
        invited_user = User.query.get(uid)
        if not invited_user or invited_user.rating_points < 1000:
            continue
        inv = RaidInvitation(room_id=room.id, from_user_id=current_user.id, to_user_id=uid)
        db.session.add(inv)
    db.session.commit()
    return jsonify({'success': True, 'room_id': room.id, 'task': task})

@raids_bp.route('/api/raids/invitations', methods=['GET'])
@login_required
def get_invitations():
    invs = RaidInvitation.query.filter_by(to_user_id=current_user.id, status='pending').all()
    result = []
    for inv in invs:
        from_user = User.query.get(inv.from_user_id)
        room = RaidRoom.query.get(inv.room_id)
        raids_data = load_raids()
        task = next((t for t in raids_data['raids'] if t['id'] == room.raid_id), None)
        result.append({
            'id': inv.id,
            'room_id': inv.room_id,
            'from_user_id': inv.from_user_id,
            'from_username': from_user.username if from_user else 'Unknown',
            'raid_title': task['title'] if task else 'Unknown',
            'status': inv.status
        })
    return jsonify({'success': True, 'invitations': result})

@raids_bp.route('/api/raids/respond_invite', methods=['POST'])
@login_required
def respond_invite():
    data = request.get_json()
    inv_id = data.get('invitation_id')
    accept = data.get('accept', False)
    inv = RaidInvitation.query.get(inv_id)
    if not inv or inv.to_user_id != current_user.id:
        return jsonify({'success': False, 'error': 'Приглашение не найдено'})
    if accept:
        inv.status = 'accepted'
        existing = RaidParticipant.query.filter_by(room_id=inv.room_id, user_id=current_user.id).first()
        if not existing:
            p = RaidParticipant(room_id=inv.room_id, user_id=current_user.id)
            db.session.add(p)
        room = RaidRoom.query.get(inv.room_id)
        if room and room.status == 'waiting':
            participants = RaidParticipant.query.filter_by(room_id=inv.room_id).count()
            if participants >= 4:
                room.status = 'in_progress'
        db.session.commit()
        return jsonify({'success': True, 'room_id': inv.room_id, 'raid_id': room.raid_id if room else None})
    else:
        inv.status = 'declined'
        db.session.commit()
        return jsonify({'success': True})

@raids_bp.route('/api/raids/room/<int:room_id>', methods=['GET'])
@login_required
def get_room(room_id):
    room = RaidRoom.query.get(room_id)
    if not room:
        return jsonify({'success': False, 'error': 'Комната не найдена'})
    participants = RaidParticipant.query.filter_by(room_id=room_id).all()
    users = []
    for p in participants:
        u = User.query.get(p.user_id)
        if u:
            users.append({'id': u.id, 'username': u.username})
    raids_data = load_raids()
    task = next((t for t in raids_data['raids'] if t['id'] == room.raid_id), None)
    return jsonify({
        'success': True,
        'room': {
            'id': room.id,
            'raid_id': room.raid_id,
            'owner_id': room.owner_id,
            'code': room.code,
            'status': room.status,
            'task': task
        },
        'participants': users
    })

@raids_bp.route('/api/raids/invite', methods=['POST'])
@login_required
def invite_to_raid():
    data = request.get_json()
    room_id = data.get('room_id')
    invite_ids = data.get('invite_ids', [])
    room = RaidRoom.query.get(room_id)
    if not room:
        return jsonify({'success': False, 'error': 'Комната не найдена'})
    for uid in invite_ids:
        if uid == current_user.id:
            continue
        invited_user = User.query.get(uid)
        if not invited_user or invited_user.rating_points < 1000:
            continue
        already = RaidInvitation.query.filter_by(room_id=room_id, to_user_id=uid, status='pending').first()
        if not already:
            inv = RaidInvitation(room_id=room_id, from_user_id=current_user.id, to_user_id=uid)
            db.session.add(inv)
    db.session.commit()
    return jsonify({'success': True})

@raids_bp.route('/api/raids/leave_room', methods=['POST'])
@login_required
def leave_room_route():
    data = request.get_json()
    room_id = data.get('room_id')
    p = RaidParticipant.query.filter_by(room_id=room_id, user_id=current_user.id).first()
    if p:
        db.session.delete(p)
        remaining = RaidParticipant.query.filter_by(room_id=room_id).count()
        if remaining == 0:
            room = RaidRoom.query.get(room_id)
            if room:
                db.session.delete(room)
                RaidInvitation.query.filter_by(room_id=room_id).delete()
        db.session.commit()
    return jsonify({'success': True})

@raids_bp.route('/api/raids/submit', methods=['POST'])
@login_required
def submit_raid():
    data = request.get_json()
    room_id = data.get('room_id')
    code = data.get('code', '')
    room = RaidRoom.query.get(room_id)
    if not room:
        return jsonify({'success': False, 'error': 'Комната не найдена'})
    is_participant = RaidParticipant.query.filter_by(room_id=room_id, user_id=current_user.id).first()
    if not is_participant:
        return jsonify({'success': False, 'error': 'Вы не участник'})
    task = next((t for t in load_raids()['raids'] if t['id'] == room.raid_id), None)
    if not task:
        return jsonify({'success': False, 'error': 'Задача не найдена'})
    current_user.increment_raid_attempts(room.raid_id)
    result = run_raid_tests(task['tests'], code)
    all_passed = all(r['passed'] for r in result['results'])
    if all_passed:
        room.code = code
        room.status = 'completed'
        participants = RaidParticipant.query.filter_by(room_id=room_id).all()
        for p in participants:
            u = User.query.get(p.user_id)
            if u:
                solved_info = u.get_raid_solved().get(room.raid_id)
                if not solved_info:
                    attempts = u.get_raid_attempts().get(room.raid_id, 1)
                    u.set_raid_solved(room.raid_id, {
                        'first_try': attempts == 1,
                        'attempts': attempts,
                        'completed_at': datetime.utcnow().isoformat()
                    })
                    u.points += task['coins']
                    u.rating_points += task['points']
        db.session.commit()
        return jsonify({'success': True, 'all_passed': True, 'message': 'Все тесты пройдены! Награда получена всеми участниками!'})
    else:
        room.code = code
        db.session.commit()
        return jsonify({
            'success': True,
            'all_passed': False,
            'results': result['results'],
            'message': 'Некоторые тесты не пройдены'
        })

@raids_bp.route('/api/raids/update_task', methods=['POST'])
@login_required
def update_raid_task():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    task_id = data.get('task_id')
    raids_data = load_raids()
    for i, t in enumerate(raids_data['raids']):
        if t['id'] == task_id:
            for key in ('title', 'description', 'difficulty', 'points', 'coins', 'requirements', 'code_start', 'tests'):
                if key in data:
                    raids_data['raids'][i][key] = data[key]
            save_raids(raids_data)
            return jsonify({'success': True})
    return jsonify({'success': False, 'error': 'Задача не найдена'})

@raids_bp.route('/api/raids/add_task', methods=['POST'])
@login_required
def add_raid_task():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    raids_data = load_raids()
    existing_ids = [t['id'] for t in raids_data['raids']]
    new_id = 'raid'
    i = 1
    while f'{new_id}{i}' in existing_ids:
        i += 1
    new_id = f'{new_id}{i}'
    task = {
        'id': new_id,
        'title': data.get('title', 'Новая задача'),
        'description': data.get('description', ''),
        'difficulty': data.get('difficulty', 'medium'),
        'points': data.get('points', 30),
        'coins': data.get('coins', 15),
        'requirements': data.get('requirements', []),
        'code_start': data.get('code_start', '# Напишите решение\n'),
        'tests': data.get('tests', [{'inputs': [''], 'expected_output': ''}])
    }
    raids_data['raids'].append(task)
    save_raids(raids_data)
    return jsonify({'success': True, 'task_id': new_id})

@raids_bp.route('/api/raids/delete_task', methods=['POST'])
@login_required
def delete_raid_task():
    if not is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    task_id = data.get('task_id')
    raids_data = load_raids()
    raids_data['raids'] = [t for t in raids_data['raids'] if t['id'] != task_id]
    save_raids(raids_data)
    return jsonify({'success': True})

@raids_bp.route('/api/raids/update_code', methods=['POST'])
@login_required
def update_room_code():
    data = request.get_json()
    room_id = data.get('room_id')
    code = data.get('code', '')
    room = RaidRoom.query.get(room_id)
    if not room:
        return jsonify({'success': False, 'error': 'Комната не найдена'})
    participant = RaidParticipant.query.filter_by(room_id=room_id, user_id=current_user.id).first()
    if not participant:
        return jsonify({'success': False, 'error': 'Вы не участник'})
    room.code = code
    db.session.commit()
    return jsonify({'success': True})

@socketio.on('join_raid_room')
def handle_join_room(data):
    room_id = data.get('room_id')
    if room_id:
        join_room(f'raid_{room_id}')

@socketio.on('leave_raid_room')
def handle_leave_room(data):
    room_id = data.get('room_id')
    if room_id:
        leave_room(f'raid_{room_id}')

@socketio.on('raid_code_update')
def handle_code_update(data):
    room_id = data.get('room_id')
    code = data.get('code', '')
    user_id = data.get('user_id')
    if room_id:
        emit('raid_code_update', {'code': code, 'user_id': user_id}, room=f'raid_{room_id}', include_self=False)
        room = RaidRoom.query.get(room_id)
        if room:
            room.code = code
            db.session.commit()
