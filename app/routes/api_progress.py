# app/routes/api_progress.py
import json

from flask import Blueprint, jsonify, request, current_app, url_for
from flask_login import login_required, current_user

from app.models.user import User
from app.utils.code_runner import load_lessons, invalidate_lessons_cache
import os
from werkzeug.utils import secure_filename
from app import db

api_bp = Blueprint('api', __name__)
LESSONS = load_lessons()

@api_bp.route('/api/available_lessons')
@login_required
def available_lessons():
    lessons_data = load_lessons()
    purchased = current_user.get_purchased_lessons()
    lessons_info = []
    for lid, data in lessons_data.items():
        is_purchased = lid in purchased
        price = data.get('price', 0) if lid != '1' else 0
        lessons_info.append({
            'id': lid,
            'title': data['title'],
            'episode': data['episode'],
            'difficulty': data['difficulty'],
            'emoji': data.get('emoji', '📚'),
            'description_short': data.get('description_short', ''),
            'is_purchased': is_purchased,
            'price': price
        })
    return jsonify({'success': True, 'lessons': lessons_info, 'user_points': current_user.points})

@api_bp.route('/api/lessons_menu')
@login_required
def lessons_menu():
    lessons_data = load_lessons()
    purchased = current_user.get_purchased_lessons()
    current_user.update_lesson_progress()
    from app import db
    db.session.commit()
    lesson_progress = current_user.get_lesson_progress()
    menu = []
    for lid, data in lessons_data.items():
        is_purchased = lid in purchased
        price = data.get('price', 0) if lid != '1' else 0
        lp = lesson_progress.get(lid, {})
        progress = lp.get('progress', 0)
        menu.append({
            'id': lid,
            'title': data['title'],
            'episode': data.get('episode', ''),
            'category': data.get('category', 'basics'),
            'emoji': data.get('emoji', '📚'),
            'description_short': data.get('description_short', ''),
            'is_purchased': is_purchased,
            'price': price,
            'progress': progress
        })
    return jsonify({'success': True, 'lessons': menu, 'user_points': current_user.points})

@api_bp.route('/api/purchase_lesson', methods=['POST'])
@login_required
def purchase_lesson():
    from flask import request
    lessons_data = load_lessons()
    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    if lesson_id not in lessons_data:
        return jsonify({'success': False, 'error': 'Урок не найден'})
    if lesson_id == '1':
        return jsonify({'success': False, 'error': 'Этот урок уже доступен'})
    if current_user.has_purchased_lesson(lesson_id):
        return jsonify({'success': False, 'error': 'Урок уже куплен'})
    price = lessons_data[lesson_id].get('price', 50)
    if current_user.points < price:
        return jsonify({'success': False, 'error': f'Недостаточно баллов. Нужно: {price}, у вас: {current_user.points}'})
    current_user.points -= price
    current_user.add_purchased_lesson(lesson_id)
    from app import db
    db.session.commit()
    return jsonify({'success': True, 'price': price, 'remaining_points': current_user.points, 'message': f'Урок "{lessons_data[lesson_id]["title"]}" успешно куплен за {price} 🪙'})

@api_bp.route('/api/progress/<int:lesson_id>')
@login_required
def progress(lesson_id):
    current_user.update_lesson_progress()
    from app import db
    db.session.commit()
    lesson_str = str(lesson_id)
    progress_data = current_user.get_lesson_progress()
    if lesson_str in progress_data:
        lp = progress_data[lesson_str]
    else:
        if lesson_str in LESSONS:
            has_matching = 1 if 'matching' in LESSONS[lesson_str] else 0
            total = len(LESSONS[lesson_str]['tasks']) + 1 + has_matching
            lp = {'completed': 0, 'total': total, 'progress': 0}
        else:
            return jsonify({'success': False, 'error': 'Урок не найден'})
    potential = 0
    if lesson_str in LESSONS:
        for task in LESSONS[lesson_str]['tasks'].values():
            potential += task['points']
        if 'quiz' in LESSONS[lesson_str]:
            potential += LESSONS[lesson_str]['quiz']['points']
        if 'matching' in LESSONS[lesson_str]:
            potential += LESSONS[lesson_str]['matching']['points']
        fg = LESSONS[lesson_str].get('tasks', {}).get('fill_gaps') or LESSONS[lesson_str].get('fill_gaps')
        if fg:
            potential += fg['points']
    completed_task_ids = current_user.get_completed_tasks()
    return jsonify({'success': True, 'progress': lp['progress'], 'completed_tasks': lp['completed'], 'total_tasks': lp['total'], 'potential_points': potential, 'points': current_user.points, 'total_rating': current_user.total_rating, 'username': current_user.username, 'all_progress': progress_data, 'purchased_hints': current_user.get_purchased_hints(), 'completed_task_ids': completed_task_ids})

@api_bp.route('/api/progress/all')
@login_required
def all_progress():
    progress_data = current_user.update_lesson_progress()
    from app import db
    db.session.commit()
    return jsonify({'success': True, 'all_progress': progress_data, 'points': current_user.points, 'username': current_user.username})

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@api_bp.route('/api/update_dialogue', methods=['POST'])
@login_required
def update_dialogue():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})

    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    dialogue_index = int(data.get('dialogue_index'))
    task_id = data.get('task_id')  # None или строка
    new_text = data.get('new_text')
    new_character = data.get('new_character')
    new_image = data.get('new_image')  # может быть None, строка URL или base64

    # Загрузка JSON
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    if task_id is None or task_id == 'null':
        target = lessons_data['lessons'][lesson_id]['dialogue'][dialogue_index]
    else:
        target = lessons_data['lessons'][lesson_id]['tasks'][task_id]['dialog'][dialogue_index]

    if new_text is not None:
        target['text'] = new_text
    if new_character is not None:
        target['character'] = new_character
    if 'new_image' in data:
        new_image = data.get('new_image')
        if new_image == "" or new_image is None:
            target.pop('image', None)
        else:
            target['image'] = new_image

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    invalidate_lessons_cache()

    return jsonify({'success': True, 'new_text': new_text})


@api_bp.route('/api/update_theory', methods=['POST'])
@login_required
def update_theory():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    new_theory = data.get('new_theory')

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    lessons_data['lessons'][lesson_id]['theory'] = new_theory

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    from app.utils.code_runner import invalidate_lessons_cache
    invalidate_lessons_cache()

    return jsonify({'success': True, 'new_theory': new_theory})


@api_bp.route('/api/update_task', methods=['POST'])
@login_required
def update_task():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    task_id = data.get('task_id')
    field = data.get('field')  # 'title', 'description', 'requirements'
    new_value = data.get('new_value')

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    if field == 'lesson_title':
        lessons_data['lessons'][lesson_id]['title'] = new_value
    elif field == 'price':
        try:
            lessons_data['lessons'][lesson_id]['price'] = int(new_value)
        except (TypeError, ValueError):
            return jsonify({'success': False, 'error': 'Неверная цена'})
    elif field in ['episode', 'difficulty']:
        lessons_data['lessons'][lesson_id][field] = new_value
    else:
        task = lessons_data['lessons'][lesson_id]['tasks'][task_id]
        if field == 'requirements':
            # предполагаем, что new_value – массив строк
            task[field] = new_value
        else:
            task[field] = new_value

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    from app.utils.code_runner import invalidate_lessons_cache
    invalidate_lessons_cache()

    return jsonify({'success': True, 'new_value': new_value})

@api_bp.route('/api/update_quiz', methods=['POST'])
@login_required
def update_quiz():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    try:
        q_index = int(data.get('q_index'))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'Неверный индекс вопроса'})
    field = data.get('field')  # 'question' или 'answer'
    new_value = data.get('new_value')

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    if lesson_id not in lessons_data['lessons']:
        return jsonify({'success': False, 'error': 'Урок не найден'})
    if 'quiz' not in lessons_data['lessons'][lesson_id]:
        return jsonify({'success': False, 'error': 'Тест не найден'})

    quiz = lessons_data['lessons'][lesson_id]['quiz']
    if q_index >= len(quiz['questions']):
        return jsonify({'success': False, 'error': 'Вопрос не найден'})

    if field == 'question':
        quiz['questions'][q_index]['question'] = new_value
    elif field == 'answer':
        try:
            ans_index = int(data.get('ans_index'))
        except (TypeError, ValueError):
            return jsonify({'success': False, 'error': 'Неверный индекс ответа'})
        if ans_index >= len(quiz['questions'][q_index]['answers']):
            return jsonify({'success': False, 'error': 'Ответ не найден'})
        quiz['questions'][q_index]['answers'][ans_index] = new_value
    else:
        return jsonify({'success': False, 'error': 'Неизвестное поле'})

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    from app.utils.code_runner import invalidate_lessons_cache
    invalidate_lessons_cache()

    return jsonify({'success': True, 'new_value': new_value})

@api_bp.route('/api/add_quiz_question', methods=['POST'])
@login_required
def add_quiz_question():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    if lesson_id not in lessons_data['lessons']:
        return jsonify({'success': False, 'error': 'Урок не найден'})
    if 'quiz' not in lessons_data['lessons'][lesson_id]:
        return jsonify({'success': False, 'error': 'Тест не найден'})

    quiz = lessons_data['lessons'][lesson_id]['quiz']
    new_index = len(quiz['questions']) + 1
    new_question_id = f"q{new_index}"
    quiz['questions'].append({
        'id': new_question_id,
        'question': 'Новый вопрос',
        'answers': [
            'Вариант 1',
            'Вариант 2',
            'Вариант 3',
            'Вариант 4'
        ],
        'correct': 0,
        'explanation': ''
    })

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    from app.utils.code_runner import invalidate_lessons_cache
    invalidate_lessons_cache()

    return jsonify({'success': True, 'question_index': new_index - 1, 'new_question': quiz['questions'][-1]})


@api_bp.route('/api/delete_dialogue', methods=['POST'])
@login_required
def delete_dialogue():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})

    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    dialogue_index = data.get('dialogue_index')
    task_id = data.get('task_id')

    if dialogue_index is None:
        return jsonify({'success': False, 'error': 'Не указан индекс диалога'})

    dialogue_index = int(dialogue_index)

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    if lesson_id not in lessons_data['lessons']:
        return jsonify({'success': False, 'error': 'Урок не найден'})

    if task_id is None or task_id == 'null':
        dialog_list = lessons_data['lessons'][lesson_id].get('dialogue', [])
    else:
        tasks = lessons_data['lessons'][lesson_id].get('tasks', {})
        if task_id not in tasks:
            return jsonify({'success': False, 'error': 'Задание не найдено'})
        dialog_list = tasks[task_id].get('dialog', [])

    if dialogue_index < 0 or dialogue_index >= len(dialog_list):
        return jsonify({'success': False, 'error': 'Диалог не найден'})

    dialog_list.pop(dialogue_index)

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    invalidate_lessons_cache()

    return jsonify({'success': True, 'message': 'Диалог удалён'})

@api_bp.route('/api/update_hint', methods=['POST'])
@login_required
def update_hint():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    task_id = data.get('task_id')
    new_hint = data.get('hint', '').strip()

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    if lesson_id not in lessons_data['lessons']:
        return jsonify({'success': False, 'error': 'Урок не найден'})
    task = lessons_data['lessons'][lesson_id]['tasks'].get(task_id)
    if not task:
        return jsonify({'success': False, 'error': 'Задание не найдено'})

    task['hint'] = new_hint

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    from app.utils.code_runner import invalidate_lessons_cache
    invalidate_lessons_cache()

    return jsonify({'success': True, 'hint': new_hint})

@api_bp.route('/api/update_matching_pair', methods=['POST'])
@login_required
def update_matching_pair():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    pair_id = data.get('pair_id')
    field = data.get('field')  # 'left' or 'right'
    new_value = data.get('new_value', '').strip()

    if not new_value:
        return jsonify({'success': False, 'error': 'Значение не может быть пустым'})

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    if lesson_id not in lessons_data['lessons'] or 'matching' not in lessons_data['lessons'][lesson_id]:
        return jsonify({'success': False, 'error': 'Сопоставление не найдено'})
    pairs = lessons_data['lessons'][lesson_id]['matching']['pairs']
    target = next((p for p in pairs if p['id'] == pair_id), None)
    if not target:
        return jsonify({'success': False, 'error': 'Пара не найдена'})

    target[field] = new_value

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    from app.utils.code_runner import invalidate_lessons_cache
    invalidate_lessons_cache()

    return jsonify({'success': True, 'new_value': new_value, 'field': field, 'pair_id': pair_id})

@api_bp.route('/api/add_matching_pair', methods=['POST'])
@login_required
def add_matching_pair():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})
    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    left = data.get('left', '').strip()
    right = data.get('right', '').strip()

    if not left or not right:
        return jsonify({'success': False, 'error': 'Оба поля должны быть заполнены'})

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    if lesson_id not in lessons_data['lessons'] or 'matching' not in lessons_data['lessons'][lesson_id]:
        return jsonify({'success': False, 'error': 'Сопоставление не найдено'})

    new_id = f"m{len(lessons_data['lessons'][lesson_id]['matching']['pairs']) + 1}"
    new_pair = {'id': new_id, 'left': left, 'right': right}
    lessons_data['lessons'][lesson_id]['matching']['pairs'].append(new_pair)

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    from app.utils.code_runner import invalidate_lessons_cache
    invalidate_lessons_cache()

    return jsonify({'success': True, 'pair': new_pair})

@api_bp.route('/api/add_dialogue', methods=['POST'])
@login_required
def add_dialogue():
    if current_user.username != 'test':
        return jsonify({'success': False, 'error': 'Доступ запрещён'})

    data = request.get_json()
    lesson_id = str(data.get('lesson_id'))
    task_id = data.get('task_id')  # None или строка
    character = data.get('character', 'narrator')
    text = data.get('text', 'Новая реплика')
    image = data.get('image')  # None, пустая строка или base64/URL

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    file_path = os.path.join(base_dir, 'lessons.json')
    with open(file_path, 'r', encoding='utf-8') as f:
        lessons_data = json.load(f)

    if lesson_id not in lessons_data['lessons']:
        return jsonify({'success': False, 'error': 'Урок не найден'})

    # Добавляем новый элемент диалога в основной блок или в конкретное задание
    if task_id is None or task_id == 'null':
        dialog_list = lessons_data['lessons'][lesson_id].setdefault('dialogue', [])
        new_item = {'text': text, 'character': character}
        if image:
            new_item['image'] = image
        dialog_list.append(new_item)
    else:
        tasks = lessons_data['lessons'][lesson_id].get('tasks', {})
        if task_id not in tasks:
            return jsonify({'success': False, 'error': 'Задание не найдено'})
        dialog_list = tasks[task_id].setdefault('dialog', [])
        new_item = {'text': text, 'character': character}
        if image:
            new_item['image'] = image
        dialog_list.append(new_item)

    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(lessons_data, f, ensure_ascii=False, indent=2)

    from app.utils.code_runner import invalidate_lessons_cache
    invalidate_lessons_cache()

    return jsonify({'success': True, 'new_item': new_item})

@api_bp.route('/api/update_profile', methods=['POST'])
@login_required
def update_profile():
    """Обновление имени пользователя и/или пароля."""
    data = request.get_json()
    new_username = data.get('username', '').strip()
    new_password = data.get('password', '')
    confirm_password = data.get('confirm_password', '')

    # Проверка нового имени (если указано)
    if new_username:
        if len(new_username) < 3:
            return jsonify({'success': False, 'error': 'Имя должно содержать минимум 3 символа'})
        # Проверка на уникальность
        existing = User.query.filter(User.username == new_username, User.id != current_user.id).first()
        if existing:
            return jsonify({'success': False, 'error': 'Пользователь с таким именем уже существует'})
        current_user.username = new_username

    # Проверка нового пароля (если указан)
    if new_password:
        if len(new_password) < 6:
            return jsonify({'success': False, 'error': 'Пароль должен содержать минимум 6 символов'})
        if new_password != confirm_password:
            return jsonify({'success': False, 'error': 'Пароли не совпадают'})
        current_user.set_password(new_password)

    db.session.commit()
    return jsonify({'success': True, 'message': 'Данные успешно обновлены'})

@api_bp.route('/api/upload_avatar', methods=['POST'])
@login_required
def upload_avatar():
    """Загрузка аватара пользователя."""
    if 'avatar' not in request.files:
        return jsonify({'success': False, 'error': 'Файл не выбран'})
    file = request.files['avatar']
    if file.filename == '':
        return jsonify({'success': False, 'error': 'Файл не выбран'})
    if not allowed_file(file.filename):
        return jsonify({'success': False, 'error': 'Неподдерживаемый формат. Используйте PNG, JPG, JPEG или GIF'})

    # Удаляем старый аватар, если есть
    if current_user.avatar:
        old_path = os.path.join(current_app.static_folder, 'avatars', current_user.avatar)
        if os.path.exists(old_path):
            os.remove(old_path)

    # Сохраняем новый файл
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"avatar_{current_user.id}.{ext}"
    save_path = os.path.join(current_app.static_folder, 'avatars')
    os.makedirs(save_path, exist_ok=True)
    file.save(os.path.join(save_path, filename))

    current_user.avatar = filename
    db.session.commit()
    return jsonify({'success': True, 'avatar_url': url_for('static', filename=f'avatars/{filename}'), 'message': 'Аватар обновлён'})

@api_bp.route('/api/get_profile')
@login_required
def get_profile():
    return jsonify({
        'success': True,
        'username': current_user.username,
        'avatar_url': current_user.get_avatar_url(),
        'points': current_user.points,
        'total_rating': current_user.total_rating
    })