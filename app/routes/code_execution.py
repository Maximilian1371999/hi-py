# app/routes/code_execution.py
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app.utils.code_runner import run_code_api_internal, check_task_api_internal, load_lessons
from app import db
import json

code_bp = Blueprint('code', __name__)
LESSONS = load_lessons()

@code_bp.route('/api/run_code', methods=['POST'])
def run_code():
    try:
        data = request.get_json()
        code = data.get('code', '')
        inputs = data.get('inputs', [])
        from app.utils.encoding import fix_encoding
        code = fix_encoding(code)
        result = run_code_api_internal(code, inputs)
        if result['success']:
            return jsonify({'success': True, 'output': result['output'].strip()})
        else:
            return jsonify({'success': False, 'output': result.get('output',''), 'error': result.get('error','')})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@code_bp.route('/api/check_task', methods=['POST'])
def check_task():
    try:
        data = request.get_json()
        lesson_id = str(data.get('lesson_id'))
        task_id = data.get('task_id')
        code = data.get('code', '')
        from app.utils.encoding import fix_encoding
        code = fix_encoding(code)
        if lesson_id not in LESSONS or task_id not in LESSONS[lesson_id]['tasks']:
            return jsonify({'success': False, 'error': 'Задание не найдено'})
        task_data = LESSONS[lesson_id]['tasks'][task_id]
        tests = task_data['tests']
        results = []
        all_passed = True
        for test in tests:
            inputs = test['inputs']
            expected = test['expected_output'].strip()
            resp = run_code_api_internal(code, inputs)
            if not resp['success']:
                results.append({'passed': False, 'error': resp.get('error',''), 'inputs': inputs, 'expected': expected, 'actual': 'Ошибка'})
                all_passed = False
            else:
                actual = resp['output'].strip()
                passed = (actual == expected)
                results.append({'passed': passed, 'inputs': inputs, 'expected': expected, 'actual': actual})
                if not passed:
                    all_passed = False
        return jsonify({'success': True, 'all_passed': all_passed, 'results': results, 'task_points': task_data['points']})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@code_bp.route('/api/submit_task', methods=['POST'])
@login_required
def submit_task():
    try:
        data = request.get_json()
        lesson_id = str(data.get('lesson_id'))
        task_id = data.get('task_id')
        code = data.get('code', '')
        from app.utils.encoding import fix_encoding
        code = fix_encoding(code)
        task_key = f"lesson{lesson_id}_{task_id}"
        if current_user.has_completed_task(task_key):
            return jsonify({'success': False, 'error': 'Задание уже выполнено'})
        check_result = check_task_api_internal(lesson_id, task_id, code)
        if not check_result['all_passed']:
            return jsonify({'success': False, 'error': 'Задание не прошло проверку', 'results': check_result['results']})
        task_data = LESSONS[lesson_id]['tasks'][task_id]
        points = task_data['points']
        current_user.points += points
        current_user.rating_points += 10
        current_user.add_completed_task(task_key)
        db.session.commit()
        return jsonify({'success': True, 'points': points, 'total_points': current_user.points, 'rating': current_user.rating_points, 'message': f'Задание выполнено! +{points} 🪙, +10 рейтинга'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@code_bp.route('/api/buy_hint', methods=['POST'])
@login_required
def buy_hint():
    try:
        data = request.get_json()
        lesson_id = str(data.get('lesson_id'))
        task_id = data.get('task_id')
        if lesson_id not in LESSONS or task_id not in LESSONS[lesson_id]['tasks']:
            return jsonify({'success': False, 'error': 'Задание не найдено'})
        task_data = LESSONS[lesson_id]['tasks'][task_id]
        if 'hint' not in task_data or not task_data['hint']:
            return jsonify({'success': False, 'error': 'Подсказка отсутствует'})
        task_key = f"lesson{lesson_id}_{task_id}"
        already_bought = current_user.has_purchased_hint(task_key)
        if already_bought:
            return jsonify({'success': True, 'hint': task_data['hint'], 'already_bought': True, 'points': current_user.points})
        if current_user.points < 1:
            return jsonify({'success': False, 'error': 'Недостаточно монет. Подсказка стоит 1 🪙'})
        current_user.points -= 1
        current_user.add_purchased_hint(task_key)
        db.session.commit()
        return jsonify({'success': True, 'hint': task_data['hint'], 'already_bought': False, 'points': current_user.points})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@code_bp.route('/api/submit_quiz', methods=['POST'])
@login_required
def submit_quiz():
    try:
        data = request.get_json()
        lesson_id = str(data.get('lesson_id'))
        answers = data.get('answers', {})
        if lesson_id not in LESSONS:
            return jsonify({'success': False, 'error': 'Урок не найден'})
        lesson_data = LESSONS[lesson_id]
        quiz = lesson_data['quiz']
        questions = quiz['questions']
        quiz_key = f"lesson{lesson_id}_quiz"
        if current_user.has_completed_task(quiz_key):
            return jsonify({'success': False, 'error': 'Тест уже пройден'})
        first_attempt = not current_user.has_taken_quiz(lesson_id)
        current_user.mark_quiz_taken(lesson_id)
        score = 0
        total = len(questions)
        results = []
        for q in questions:
            qid = q['id']
            user_ans = answers.get(qid)
            correct_idx = q['correct']
            if user_ans is not None and str(user_ans) == str(correct_idx):
                score += 1
                results.append({'question': q['question'], 'correct': True, 'user_answer': q['answers'][int(user_ans)], 'correct_answer': q['answers'][correct_idx], 'explanation': q['explanation']})
            else:
                user_txt = q['answers'][int(user_ans)] if user_ans is not None else 'Нет ответа'
                results.append({'question': q['question'], 'correct': False, 'user_answer': user_txt, 'correct_answer': q['answers'][correct_idx], 'explanation': q['explanation']})
        passing = quiz.get('passing_score', total)
        passed = score >= passing
        if passed and first_attempt:
            points = min(score, 5)  # 1-5 монет за первое прохождение
            rating_gain = score * 2  # +2 рейтинга за каждый правильный ответ
            current_user.points += points
            current_user.rating_points += rating_gain
            current_user.add_completed_task(quiz_key)
            db.session.commit()
        elif passed:
            points = 0
            rating_gain = 0
            current_user.add_completed_task(quiz_key)
            db.session.commit()
        else:
            points = 0
            rating_gain = 0
        return jsonify({'success': True, 'passed': passed, 'score': score, 'total': total, 'points': points, 'total_points': current_user.points, 'rating': current_user.rating_points, 'results': results, 'message': f'Тест {"пройден" if passed else "не пройден"}. Правильных ответов: {score} из {total}. Заработано: {points} 🪙, +{rating_gain} рейтинга'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@code_bp.route('/api/submit_matching', methods=['POST'])
@login_required
def submit_matching():
    try:
        data = request.get_json()
        lesson_id = str(data.get('lesson_id'))
        matches = data.get('matches', {})
        if lesson_id not in LESSONS or 'matching' not in LESSONS[lesson_id]:
            return jsonify({'success': False, 'error': 'Сопоставление не найдено'})
        matching_data = LESSONS[lesson_id]['matching']
        correct = 0
        total = len(matching_data['pairs'])
        for pair in matching_data['pairs']:
            pid = pair['id']
            user_match = matches.get(str(pid))
            if user_match == pid:
                correct += 1
        pp = matching_data.get('points_per_match', 1)
        max_points = matching_data['points']
        matching_key = f"lesson{lesson_id}_matching"
        first_time = not current_user.has_completed_task(matching_key)
        if first_time:
            reward = min(correct * pp, max_points)
            rating_gain = correct  # +1 рейтинга за каждую правильную пару
            current_user.points += reward
            current_user.rating_points += rating_gain
            current_user.add_completed_task(matching_key)
            db.session.commit()
        else:
            reward = 0
            rating_gain = 0
        return jsonify({
            'success': True,
            'score': correct, 'total': total,
            'points': reward,
            'rating': current_user.rating_points,
            'total_points': current_user.points,
            'first_time': first_time,
            'message': f'Правильных сопоставлений: {correct} из {total}. Заработано: {reward} 🪙'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@code_bp.route('/api/submit_fill_gaps', methods=['POST'])
@login_required
def submit_fill_gaps():
    try:
        data = request.get_json()
        lesson_id = str(data.get('lesson_id'))
        answers = data.get('answers', {})
        if lesson_id not in LESSONS:
            return jsonify({'success': False, 'error': 'Урок не найден'})
        # fill_gaps может быть как на уровне урока, так и внутри tasks
        tasks = LESSONS[lesson_id].get('tasks', {})
        fg = tasks.get('fill_gaps') or LESSONS[lesson_id].get('fill_gaps')
        if not fg:
            return jsonify({'success': False, 'error': 'Задание не найдено'})
        results = {}
        all_correct = True
        for g in fg['gaps']:
            user_ans = answers.get(g['id'], '').strip().lower()
            correct_ans = g['answer'].strip().lower()
            is_correct = user_ans == correct_ans
            results[g['id']] = is_correct
            if not is_correct:
                all_correct = False
        key = f"lesson{lesson_id}_fill_gaps"
        first_time = not current_user.has_completed_task(key)
        if all_correct and first_time:
            points = fg.get('points', 1)
            current_user.points += points
            current_user.rating_points += 10
            current_user.add_completed_task(key)
            db.session.commit()
        else:
            points = 0
            if all_correct:
                current_user.add_completed_task(key)
                db.session.commit()
        total = len(fg['gaps'])
        correct_count = sum(1 for v in results.values() if v)
        return jsonify({
            'success': True,
            'all_correct': all_correct,
            'results': results,
            'score': correct_count,
            'total': total,
            'points': points,
            'total_points': current_user.points,
            'rating': current_user.rating_points,
            'message': f'Верно: {correct_count} из {total}. Заработано: {points} 🪙, +10 рейтинга' if all_correct else f'Верно: {correct_count} из {total}. Исправьте ошибки и попробуйте снова.'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@code_bp.route('/api/submit_fix_code', methods=['POST'])
@login_required
def submit_fix_code():
    try:
        data = request.get_json()
        lesson_id = str(data.get('lesson_id'))
        task_id = data.get('task_id')
        code = data.get('code', '')
        if lesson_id not in LESSONS:
            return jsonify({'success': False, 'error': 'Урок не найден'})
        tasks = LESSONS[lesson_id].get('tasks', {})
        fc = tasks.get(task_id)
        if not fc or 'broken_code' not in fc:
            return jsonify({'success': False, 'error': 'Задание не найдено'})
        errors = fc.get('errors', [])
        broken_lines = fc['broken_code'].split('\n')
        user_lines = code.split('\n')
        error_results = []
        fixed_count = 0
        for err in errors:
            line_idx = err['line'] - 1
            if line_idx < len(broken_lines) and line_idx < len(user_lines):
                fixed = user_lines[line_idx].strip() != broken_lines[line_idx].strip()
            else:
                fixed = line_idx >= len(broken_lines)
            if fixed:
                fixed_count += 1
            error_results.append({'line': err['line'], 'message': err['message'], 'fixed': fixed})
        from app.utils.code_runner import run_code_api_internal
        tests = fc.get('tests', [])
        test_results = []
        all_tests_passed = True
        for test in tests:
            inputs = test['inputs']
            expected = test['expected_output'].strip()
            resp = run_code_api_internal(code, inputs)
            if not resp['success']:
                test_results.append({'passed': False, 'error': resp.get('error', 'Ошибка'), 'inputs': inputs, 'expected': expected, 'actual': 'Ошибка'})
                all_tests_passed = False
            else:
                actual = resp['output'].strip()
                passed = (actual == expected)
                test_results.append({'passed': passed, 'inputs': inputs, 'expected': expected, 'actual': actual})
                if not passed:
                    all_tests_passed = False
        all_fixed = fixed_count == len(errors)
        all_correct = all_fixed and all_tests_passed
        key = f"lesson{lesson_id}_{task_id}"
        first_time = not current_user.has_completed_task(key)
        if all_correct and first_time:
            points = fc.get('points', 1)
            current_user.points += points
            current_user.rating_points += 10
            current_user.add_completed_task(key)
            db.session.commit()
        else:
            points = 0
            if all_correct:
                current_user.add_completed_task(key)
                db.session.commit()
        return jsonify({
            'success': True,
            'all_correct': all_correct,
            'all_fixed': all_fixed,
            'all_tests_passed': all_tests_passed,
            'error_results': error_results,
            'test_results': test_results,
            'fixed_count': fixed_count,
            'total_errors': len(errors),
            'points': points,
            'total_points': current_user.points
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@code_bp.route('/api/submit_legendary_speed', methods=['POST'])
@login_required
def submit_legendary_speed():
    try:
        data = request.get_json()
        lesson_id = str(data.get('lesson_id'))
        code = data.get('code', '')
        from app.utils.encoding import fix_encoding
        code = fix_encoding(code)
        if lesson_id not in LESSONS or 'legendary' not in LESSONS[lesson_id]:
            return jsonify({'success': False, 'error': 'Легендарное задание не найдено'})
        from app.routes.social import check_lesson_100
        check = check_lesson_100(lesson_id)
        if check:
            return check
        speed_data = LESSONS[lesson_id]['legendary']['speed_coding']
        task_key = f"lesson{lesson_id}_legendary_speed"
        if current_user.has_completed_task(task_key):
            return jsonify({'success': False, 'error': 'Задание уже выполнено'})
        tests = speed_data['tests']
        test_results = []
        all_passed = True
        for i, test in enumerate(tests):
            inputs = test.get('inputs', [])
            expected = test['expected_output'].strip()
            resp = run_code_api_internal(code, inputs)
            if not resp['success']:
                test_results.append({'test': i + 1, 'passed': False, 'input': inputs, 'expected': expected, 'got': resp.get('error', 'Ошибка')})
                all_passed = False
            else:
                actual = resp['output'].strip()
                passed = (actual == expected)
                test_results.append({'test': i + 1, 'passed': passed, 'input': inputs, 'expected': expected, 'got': actual})
                if not passed:
                    all_passed = False
        if not all_passed:
            return jsonify({'success': False, 'error': 'Задание не прошло проверку', 'results': test_results})
        points = speed_data.get('points', 50)
        rating = speed_data.get('rating', 15)
        current_user.points += points
        current_user.rating_points += rating
        current_user.add_completed_task(task_key)
        db.session.commit()
        return jsonify({'success': True, 'points': points, 'total_points': current_user.points, 'rating': current_user.rating_points, 'message': f'Легендарное задание выполнено! +{points} 🪙, +{rating} ⭐'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@code_bp.route('/api/submit_legendary_cards', methods=['POST'])
@login_required
def submit_legendary_cards():
    try:
        data = request.get_json()
        lesson_id = str(data.get('lesson_id'))
        answers = data.get('answers', [])
        if lesson_id not in LESSONS or 'legendary' not in LESSONS[lesson_id]:
            return jsonify({'success': False, 'error': 'Легендарное задание не найдено'})
        from app.routes.social import check_lesson_100
        check = check_lesson_100(lesson_id)
        if check:
            return check
        cards_data = LESSONS[lesson_id]['legendary']['time_cards']
        task_key = f"lesson{lesson_id}_legendary_cards"
        if current_user.has_completed_task(task_key):
            return jsonify({'success': False, 'error': 'Задание уже выполнено'})
        answer_map = {a['id']: a['answer'] for a in answers}
        results = []
        correct_count = 0
        for q in cards_data['questions']:
            user_answer = answer_map.get(q['id'], '')
            if q['type'] == 'choice':
                is_correct = str(user_answer) == str(q['correct'])
            else:
                is_correct = str(user_answer).strip().lower() == str(q['answer']).strip().lower()
            if is_correct:
                correct_count += 1
            results.append({
                'id': q['id'],
                'correct': is_correct,
                'correct_answer': q['answers'][q['correct']] if q['type'] == 'choice' else q['answer']
            })
        total = len(cards_data['questions'])
        points = cards_data.get('points', 50)
        rating = cards_data.get('rating', 15)
        current_user.points += points
        current_user.rating_points += rating
        current_user.add_completed_task(task_key)
        db.session.commit()
        return jsonify({
            'success': True,
            'correct': correct_count,
            'total': total,
            'points': points,
            'total_points': current_user.points,
            'rating': current_user.rating_points,
            'results': results,
            'message': f'Карточки пройдены! {correct_count}/{total} правильно. +{points} 🪙, +{rating} ⭐'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})