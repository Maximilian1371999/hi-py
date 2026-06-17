import json
from datetime import date

from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user

from app.models.user import User
from app.models.comment import Comment, CommentReaction, CommentReport, LessonChatMessage, ChatMessageReaction, ChatMessageReport
from app.utils.code_runner import load_lessons
from app import db

social_bp = Blueprint('social', __name__)

@social_bp.route('/api/search_users')
@login_required
def search_users():
    query = request.args.get('q', '').strip().lower()
    users = User.query.filter(User.id != current_user.id).order_by(User.username).all()
    results = []
    for u in users:
        if query and query not in u.username.lower():
            continue
        results.append({
            'id': u.id,
            'username': u.username,
            'avatar_url': u.get_avatar_url(),
            'is_friend': u.id in current_user.get_friends(),
            'has_incoming_request': u.id in current_user.get_friend_requests_received(),
            'has_outgoing_request': u.id in current_user.get_friend_requests_sent(),
        })
    return jsonify({'success': True, 'users': results})

@social_bp.route('/api/send_friend_request', methods=['POST'])
@login_required
def send_friend_request():
    data = request.get_json()
    target_id = data.get('user_id')
    if not target_id or target_id == current_user.id:
        return jsonify({'success': False, 'error': 'Некорректный пользователь'})
    target = User.query.get(target_id)
    if not target:
        return jsonify({'success': False, 'error': 'Пользователь не найден'})
    if target_id in current_user.get_friends():
        return jsonify({'success': False, 'error': 'Уже в друзьях'})
    if target_id in current_user.get_friend_requests_sent():
        return jsonify({'success': False, 'error': 'Запрос уже отправлен'})
    current_user.add_friend_request_sent(target_id)
    target.add_friend_request_received(current_user.id)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Запрос в друзья отправлен'})

@social_bp.route('/api/accept_friend_request', methods=['POST'])
@login_required
def accept_friend_request():
    data = request.get_json()
    sender_id = data.get('user_id')
    if not sender_id:
        return jsonify({'success': False, 'error': 'Некорректный пользователь'})
    sender = User.query.get(sender_id)
    if not sender:
        return jsonify({'success': False, 'error': 'Пользователь не найден'})
    sender.remove_friend_request_sent(current_user.id)
    current_user.remove_friend_request_received(sender_id)
    current_user.add_friend(sender_id)
    sender.add_friend(current_user.id)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Запрос принят'})

@social_bp.route('/api/reject_friend_request', methods=['POST'])
@login_required
def reject_friend_request():
    data = request.get_json()
    sender_id = data.get('user_id')
    if not sender_id:
        return jsonify({'success': False, 'error': 'Некорректный пользователь'})
    sender = User.query.get(sender_id)
    if sender:
        sender.remove_friend_request_sent(current_user.id)
    current_user.remove_friend_request_received(sender_id)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Запрос отклонён'})

@social_bp.route('/api/remove_friend', methods=['POST'])
@login_required
def remove_friend():
    data = request.get_json()
    friend_id = data.get('user_id')
    if not friend_id:
        return jsonify({'success': False, 'error': 'Некорректный пользователь'})
    friend = User.query.get(friend_id)
    if friend:
        friend.remove_friend(current_user.id)
    current_user.remove_friend(friend_id)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Пользователь удалён из друзей'})

@social_bp.route('/api/friends')
@login_required
def get_friends():
    friend_ids = current_user.get_friends()
    friends_data = []
    for fid in friend_ids:
        u = User.query.get(fid)
        if not u:
            continue
        friends_data.append({
            'id': u.id,
            'username': u.username,
            'avatar_url': u.get_avatar_url(),
            'points': u.points,
            'total_rating': u.total_rating,
            'completed_tasks': len(u.get_completed_tasks()),
        })
    return jsonify({'success': True, 'friends': friends_data})

@social_bp.route('/api/friend_requests')
@login_required
def get_friend_requests():
    req_ids = current_user.get_friend_requests_received()
    requests_data = []
    for rid in req_ids:
        u = User.query.get(rid)
        if not u:
            continue
        requests_data.append({
            'id': u.id,
            'username': u.username,
            'avatar_url': u.get_avatar_url(),
        })
    return jsonify({'success': True, 'requests': requests_data})

@social_bp.route('/api/rating')
@login_required
def get_rating():
    users = User.query.order_by(User.rating_points.desc()).all()
    rating_data = []
    for i, u in enumerate(users, 1):
        rating_data.append({
            'rank': i,
            'id': u.id,
            'username': u.username,
            'avatar_url': u.get_avatar_url(),
            'points': u.points,
            'rating_points': u.rating_points,
            'total_rating': u.total_rating,
        })
    return jsonify({'success': True, 'rating': rating_data})

@social_bp.route('/api/convert_rating', methods=['POST'])
@login_required
def convert_rating():
    data = request.get_json()
    coins = int(data.get('coins', 0))
    if coins <= 0:
        return jsonify({'success': False, 'error': 'Некорректное количество монет'})
    if current_user.points < coins:
        return jsonify({'success': False, 'error': 'Недостаточно монет'})
    gained_rating = coins * 10
    current_user.points -= coins
    current_user.rating_points += gained_rating
    db.session.commit()
    return jsonify({
        'success': True,
        'message': f'Конвертировано {coins} 🪙 → {gained_rating} рейтинга',
        'points': current_user.points,
        'rating_points': current_user.rating_points,
        'total_rating': current_user.total_rating,
    })

@social_bp.route('/api/daily_bonus')
@login_required
def daily_bonus():
    today = date.today().isoformat()
    already_claimed = (current_user.last_login_date == today)
    if already_claimed:
        return jsonify({
            'success': True,
            'claimed': True,
            'streak': current_user.daily_streak,
            'message': 'Бонус за сегодня уже получен',
        })
    streak = current_user.daily_streak
    if streak < 5:
        streak += 1
        bonus = streak
    else:
        bonus = streak + 5
    current_user.points += bonus
    current_user.daily_streak = streak
    current_user.last_login_date = today
    db.session.commit()
    return jsonify({
        'success': True,
        'claimed': False,
        'streak': streak,
        'bonus': bonus,
        'total_points': current_user.points,
        'message': f'Ежедневный бонус: +{bonus} 🪙 (день {streak})',
    })

@social_bp.route('/api/friend_progress/<int:user_id>')
@login_required
def friend_progress(user_id):
    if user_id not in current_user.get_friends():
        return jsonify({'success': False, 'error': 'Пользователь не в списке друзей'})
    u = User.query.get(user_id)
    if not u:
        return jsonify({'success': False, 'error': 'Пользователь не найден'})
    return jsonify({
        'success': True,
        'username': u.username,
        'points': u.points,
        'total_rating': u.total_rating,
        'completed_tasks': u.get_completed_tasks(),
        'lesson_progress': u.get_lesson_progress(),
        'avatar_url': u.get_avatar_url(),
    })

# ============ COMMENT ENDPOINTS ============

@social_bp.route('/api/task_comments/<task_key>')
@login_required
def get_task_comments(task_key):
    comments = Comment.query.filter_by(task_key=task_key).order_by(Comment.created_at.desc()).all()
    # collect user's reactions for these comments
    comment_ids = [c.id for c in comments]
    user_reactions = {}
    if comment_ids:
        reactions = CommentReaction.query.filter(
            CommentReaction.user_id == current_user.id,
            CommentReaction.comment_id.in_(comment_ids)
        ).all()
        for r in reactions:
            user_reactions[r.comment_id] = r.reaction

    result = []
    for c in comments:
        d = c.to_dict()
        u = User.query.get(c.user_id)
        d['username'] = u.username if u else 'Unknown'
        d['avatar_url'] = u.get_avatar_url() if u else ''
        d['user_reaction'] = user_reactions.get(c.id, None)
        result.append(d)
    return jsonify({'success': True, 'comments': result})

@social_bp.route('/api/add_comment', methods=['POST'])
@login_required
def add_comment():
    data = request.get_json()
    task_key = data.get('task_key')
    text = data.get('text', '').strip()
    if not task_key or not text:
        return jsonify({'success': False, 'error': 'Некорректные данные'}), 400
    if task_key not in current_user.get_completed_tasks():
        return jsonify({'success': False, 'error': 'Сначала выполните задание'}), 403
    existing = Comment.query.filter_by(task_key=task_key, user_id=current_user.id).first()
    if existing:
        return jsonify({'success': False, 'error': 'Вы уже оставили комментарий к этому заданию'}), 400
    comment = Comment(task_key=task_key, user_id=current_user.id, text=text)
    db.session.add(comment)
    db.session.commit()
    d = comment.to_dict()
    d['username'] = current_user.username
    d['avatar_url'] = current_user.get_avatar_url()
    d['user_reaction'] = None
    return jsonify({'success': True, 'comment': d})

@social_bp.route('/api/comment_react', methods=['POST'])
@login_required
def comment_react():
    data = request.get_json()
    comment_id = data.get('comment_id')
    reaction = data.get('reaction')
    if reaction not in ('like', 'dislike'):
        return jsonify({'success': False, 'error': 'Неизвестная реакция'}), 400
    comment = Comment.query.get(comment_id)
    if not comment:
        return jsonify({'success': False, 'error': 'Комментарий не найден'}), 404

    existing = CommentReaction.query.filter_by(
        user_id=current_user.id, comment_id=comment_id
    ).first()

    if existing:
        if existing.reaction == reaction:
            # toggle off: remove reaction
            db.session.delete(existing)
            if reaction == 'like':
                comment.likes = max(0, (comment.likes or 0) - 1)
            else:
                comment.dislikes = max(0, (comment.dislikes or 0) - 1)
            db.session.commit()
            return jsonify({
                'success': True,
                'likes': comment.likes,
                'dislikes': comment.dislikes,
                'user_reaction': None
            })
        else:
            # switch reaction
            old_reaction = existing.reaction
            existing.reaction = reaction
            if old_reaction == 'like':
                comment.likes = max(0, (comment.likes or 0) - 1)
            else:
                comment.dislikes = max(0, (comment.dislikes or 0) - 1)
            if reaction == 'like':
                comment.likes = (comment.likes or 0) + 1
            else:
                comment.dislikes = (comment.dislikes or 0) + 1
            db.session.commit()
            return jsonify({
                'success': True,
                'likes': comment.likes,
                'dislikes': comment.dislikes,
                'user_reaction': reaction
            })
    else:
        # new reaction
        if reaction == 'like':
            comment.likes = (comment.likes or 0) + 1
        else:
            comment.dislikes = (comment.dislikes or 0) + 1
        r = CommentReaction(user_id=current_user.id, comment_id=comment_id, reaction=reaction)
        db.session.add(r)
        db.session.commit()
        return jsonify({
            'success': True,
            'likes': comment.likes,
            'dislikes': comment.dislikes,
            'user_reaction': reaction
        })

@social_bp.route('/api/delete_comment', methods=['POST'])
@login_required
def delete_comment():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Только администратор может удалять комментарии'}), 403
    data = request.get_json()
    comment_id = data.get('comment_id')
    comment = Comment.query.get(comment_id)
    if not comment:
        return jsonify({'success': False, 'error': 'Комментарий не найден'}), 404
    # delete all reactions first
    CommentReaction.query.filter_by(comment_id=comment_id).delete()
    db.session.delete(comment)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Комментарий удалён'})

REPORT_REASONS = [
    "Оскорбление других участников",
    "Нецензурная речь",
    "Реклама услуг",
    "Ссылки на внешние источники",
    "Другое"
]

@social_bp.route('/api/comment_report', methods=['POST'])
@login_required
def submit_report():
    data = request.get_json()
    comment_id = data.get('comment_id')
    reason = data.get('reason')
    custom_text = data.get('custom_text', '').strip()

    comment = Comment.query.get(comment_id)
    if not comment:
        return jsonify({'success': False, 'error': 'Комментарий не найден'}), 404
    if reason not in REPORT_REASONS:
        return jsonify({'success': False, 'error': 'Некорректная причина'}), 400
    if reason == 'Другое' and not custom_text:
        return jsonify({'success': False, 'error': 'Опишите причину жалобы'}), 400

    existing = CommentReport.query.filter_by(comment_id=comment_id, reporter_id=current_user.id, status='pending').first()
    if existing:
        return jsonify({'success': False, 'error': 'Вы уже отправили жалобу на этот комментарий'}), 400

    report = CommentReport(comment_id=comment_id, reporter_id=current_user.id, reason=reason, custom_text=custom_text)
    db.session.add(report)
    db.session.commit()
    return jsonify({'success': True})

@social_bp.route('/api/reports', methods=['GET'])
@login_required
def get_reports():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'}), 403
    reports = CommentReport.query.filter_by(status='pending').order_by(CommentReport.created_at.desc()).all()
    result = []
    for r in reports:
        comment_obj = Comment.query.get(r.comment_id)
        if not comment_obj:
            continue
        user = User.query.get(comment_obj.user_id)
        reporter = User.query.get(r.reporter_id)
        result.append({
            'id': r.id,
            'comment_id': r.comment_id,
            'comment_text': comment_obj.text,
            'comment_author': user.username if user else 'Unknown',
            'comment_author_avatar': user.get_avatar_url() if user else '',
            'reporter_username': reporter.username if reporter else 'Unknown',
            'reason': r.reason,
            'custom_text': r.custom_text,
            'created_at': r.created_at.isoformat()
        })
    return jsonify({'success': True, 'reports': result, 'count': len(result)})

@social_bp.route('/api/report_resolve', methods=['POST'])
@login_required
def resolve_report():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'}), 403
    data = request.get_json()
    report_id = data.get('report_id')
    action = data.get('action')

    report = CommentReport.query.get(report_id)
    if not report:
        return jsonify({'success': False, 'error': 'Жалоба не найдена'}), 404

    if action == 'delete':
        CommentReaction.query.filter_by(comment_id=report.comment_id).delete()
        Comment.query.filter_by(id=report.comment_id).delete()
    elif action != 'dismiss':
        return jsonify({'success': False, 'error': 'Некорректное действие'}), 400

    report.status = 'resolved'
    db.session.commit()
    return jsonify({'success': True, 'message': 'Комментарий удалён' if action == 'delete' else 'Жалоба отклонена'})

@social_bp.route('/api/lesson_chat/<int:lesson_id>', methods=['GET'])
@login_required
def get_lesson_chat(lesson_id):
    messages = LessonChatMessage.query.filter_by(lesson_id=lesson_id, parent_id=None).order_by(LessonChatMessage.created_at.asc()).all()
    result = []
    for msg in messages:
        d = msg.to_dict(current_user_id=current_user.id)
        d['replies'] = [r.to_dict(current_user_id=current_user.id) for r in msg.replies.order_by(LessonChatMessage.created_at.asc()).all()]
        result.append(d)
    return jsonify({'success': True, 'messages': result})

@social_bp.route('/api/lesson_chat_add', methods=['POST'])
@login_required
def add_lesson_chat_message():
    data = request.get_json()
    lesson_id = data.get('lesson_id')
    text = data.get('text', '').strip()
    if not lesson_id or not text:
        return jsonify({'success': False, 'error': 'Заполните все поля'}), 400

    if len(text) > 1000:
        return jsonify({'success': False, 'error': 'Максимум 1000 символов'}), 400

    err = check_lesson_100(lesson_id)
    if err:
        return err

    msg = LessonChatMessage(lesson_id=lesson_id, user_id=current_user.id, text=text)
    db.session.add(msg)
    db.session.commit()
    return jsonify({'success': True, 'message': msg.to_dict(current_user_id=current_user.id)})

@social_bp.route('/api/lesson_chat_reply', methods=['POST'])
@login_required
def reply_to_lesson_chat():
    data = request.get_json()
    message_id = data.get('message_id')
    text = data.get('text', '').strip()
    if not message_id or not text:
        return jsonify({'success': False, 'error': 'Заполните все поля'}), 400
    if len(text) > 1000:
        return jsonify({'success': False, 'error': 'Максимум 1000 символов'}), 400

    parent = LessonChatMessage.query.get(message_id)
    if not parent:
        return jsonify({'success': False, 'error': 'Сообщение не найдено'}), 404
    if parent.parent_id is not None:
        return jsonify({'success': False, 'error': 'Нельзя ответить на ответ'}), 400

    err = check_lesson_100(parent.lesson_id)
    if err:
        return err

    reply = LessonChatMessage(lesson_id=parent.lesson_id, user_id=current_user.id, parent_id=message_id, text=text)
    db.session.add(reply)
    db.session.commit()
    return jsonify({'success': True, 'message': reply.to_dict(current_user_id=current_user.id)})

@social_bp.route('/api/lesson_chat_react', methods=['POST'])
@login_required
def react_to_lesson_chat():
    data = request.get_json()
    message_id = data.get('message_id')
    reaction = data.get('reaction')
    if not message_id or reaction not in ('like', 'dislike'):
        return jsonify({'success': False, 'error': 'Некорректные данные'}), 400

    existing = ChatMessageReaction.query.filter_by(message_id=message_id, user_id=current_user.id).first()
    if existing:
        if existing.reaction == reaction:
            db.session.delete(existing)
            db.session.commit()
            user_reaction = None
        else:
            existing.reaction = reaction
            db.session.commit()
            user_reaction = reaction
    else:
        r = ChatMessageReaction(message_id=message_id, user_id=current_user.id, reaction=reaction)
        db.session.add(r)
        db.session.commit()
        user_reaction = reaction

    likes = ChatMessageReaction.query.filter_by(message_id=message_id, reaction='like').count()
    dislikes = ChatMessageReaction.query.filter_by(message_id=message_id, reaction='dislike').count()
    return jsonify({'success': True, 'likes': likes, 'dislikes': dislikes, 'user_reaction': user_reaction})

@social_bp.route('/api/lesson_chat_delete', methods=['POST'])
@login_required
def delete_lesson_chat_message():
    data = request.get_json()
    message_id = data.get('message_id')
    msg = LessonChatMessage.query.get(message_id)
    if not msg:
        return jsonify({'success': False, 'error': 'Сообщение не найдено'}), 404
    if msg.user_id != current_user.id and current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Недостаточно прав'}), 403

    ChatMessageReaction.query.filter_by(message_id=message_id).delete()
    ChatMessageReport.query.filter_by(message_id=message_id).delete()
    replies = LessonChatMessage.query.filter_by(parent_id=message_id).all()
    for reply in replies:
        ChatMessageReaction.query.filter_by(message_id=reply.id).delete()
        ChatMessageReport.query.filter_by(message_id=reply.id).delete()
        db.session.delete(reply)
    db.session.delete(msg)
    db.session.commit()
    return jsonify({'success': True})

@social_bp.route('/api/lesson_chat_report', methods=['POST'])
@login_required
def submit_chat_report():
    data = request.get_json()
    message_id = data.get('message_id')
    reason = data.get('reason')
    custom_text = data.get('custom_text', '').strip()

    msg = LessonChatMessage.query.get(message_id)
    if not msg:
        return jsonify({'success': False, 'error': 'Сообщение не найдено'}), 404
    if reason not in REPORT_REASONS:
        return jsonify({'success': False, 'error': 'Некорректная причина'}), 400
    if reason == 'Другое' and not custom_text:
        return jsonify({'success': False, 'error': 'Опишите причину жалобы'}), 400

    existing = ChatMessageReport.query.filter_by(message_id=message_id, reporter_id=current_user.id, status='pending').first()
    if existing:
        return jsonify({'success': False, 'error': 'Вы уже отправили жалобу на это сообщение'}), 400

    report = ChatMessageReport(message_id=message_id, reporter_id=current_user.id, reason=reason, custom_text=custom_text)
    db.session.add(report)
    db.session.commit()
    return jsonify({'success': True})

@social_bp.route('/api/chat_reports', methods=['GET'])
@login_required
def get_chat_reports():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'}), 403
    reports = ChatMessageReport.query.filter_by(status='pending').order_by(ChatMessageReport.created_at.desc()).all()
    result = []
    for r in reports:
        msg_obj = LessonChatMessage.query.get(r.message_id)
        if not msg_obj:
            continue
        user = User.query.get(msg_obj.user_id)
        reporter = User.query.get(r.reporter_id)
        result.append({
            'id': r.id,
            'message_id': r.message_id,
            'message_text': msg_obj.text,
            'message_author': user.username if user else 'Unknown',
            'message_author_avatar': user.get_avatar_url() if user else '',
            'reporter_username': reporter.username if reporter else 'Unknown',
            'reason': r.reason,
            'custom_text': r.custom_text,
            'created_at': r.created_at.isoformat(),
            'lesson_id': msg_obj.lesson_id,
        })
    return jsonify({'success': True, 'reports': result, 'count': len(result)})

@social_bp.route('/api/chat_report_resolve', methods=['POST'])
@login_required
def resolve_chat_report():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'}), 403
    data = request.get_json()
    report_id = data.get('report_id')
    action = data.get('action')

    report = ChatMessageReport.query.get(report_id)
    if not report:
        return jsonify({'success': False, 'error': 'Жалоба не найдена'}), 404

    if action == 'delete':
        msg = LessonChatMessage.query.get(report.message_id)
        if msg:
            ChatMessageReaction.query.filter_by(message_id=report.message_id).delete()
            ChatMessageReport.query.filter_by(message_id=report.message_id).delete()
            replies = LessonChatMessage.query.filter_by(parent_id=report.message_id).all()
            for reply in replies:
                ChatMessageReaction.query.filter_by(message_id=reply.id).delete()
                ChatMessageReport.query.filter_by(message_id=reply.id).delete()
                db.session.delete(reply)
            db.session.delete(msg)
    elif action != 'dismiss':
        return jsonify({'success': False, 'error': 'Некорректное действие'}), 400

    report.status = 'resolved'
    db.session.commit()
    return jsonify({'success': True, 'message': 'Сообщение удалено' if action == 'delete' else 'Жалоба отклонена'})

def check_lesson_100(lesson_id):
    if current_user.username == 'test':
        return None
    lessons = load_lessons()
    lesson = lessons.get(str(lesson_id))
    if not lesson:
        return jsonify({'success': False, 'error': 'Урок не найден'}), 404
    completed = json.loads(current_user.completed_tasks)
    total = len(lesson.get('tasks', {}))
    if lesson.get('quiz'):
        total += 1
    if lesson.get('matching'):
        total += 1
    completed_count = sum(1 for k in lesson.get('tasks', {}) if f"lesson{lesson_id}_{k}" in completed)
    if lesson.get('quiz') and f"lesson{lesson_id}_quiz" in completed:
        completed_count += 1
    if lesson.get('matching') and f"lesson{lesson_id}_matching" in completed:
        completed_count += 1
    if completed_count < total:
        return jsonify({'success': False, 'error': 'Урок не пройден на 100%'}), 403
    return None
