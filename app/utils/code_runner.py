# app/utils/code_runner.py
import subprocess
import tempfile
import os
import sys
import json
from app.utils.encoding import fix_encoding

LESSONS_CACHE = None

def load_lessons():
    global LESSONS_CACHE
    if LESSONS_CACHE is None:
        with open('lessons.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
            LESSONS_CACHE = data['lessons']
    return LESSONS_CACHE

def invalidate_lessons_cache():
    global LESSONS_CACHE
    LESSONS_CACHE = None
def run_code_api_internal(code, inputs):
    try:
        code = fix_encoding(code)
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
            modified_code = f"""import sys
class InputSimulator:
    def __init__(self, inputs):
        self.inputs = inputs
        self.index = 0
    def input(self, prompt=''):
        if self.index < len(self.inputs):
            value = self.inputs[self.index]
            self.index += 1
            return str(value)
        return ''
input_simulator = InputSimulator({inputs})
input = input_simulator.input
{code}
"""
            f.write(modified_code)
            temp_file = f.name
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'
        result = subprocess.run([sys.executable, temp_file], capture_output=True, text=True, timeout=5, env=env, encoding='utf-8')
        os.unlink(temp_file)
        if result.stderr:
            return {'success': False, 'output': result.stdout, 'error': result.stderr}
        return {'success': True, 'output': result.stdout}
    except subprocess.TimeoutExpired:
        os.unlink(temp_file)
        return {'success': False, 'error': 'Превышено время выполнения'}
    except Exception as e:
        if os.path.exists(temp_file):
            os.unlink(temp_file)
        return {'success': False, 'error': str(e)}

OLYMP_CACHE = None

def load_olymp():
    global OLYMP_CACHE
    if OLYMP_CACHE is None:
        with open('olymp.json', 'r', encoding='utf-8') as f:
            OLYMP_CACHE = json.load(f)
    return OLYMP_CACHE

def invalidate_olymp_cache():
    global OLYMP_CACHE
    OLYMP_CACHE = None

def run_olymp_tests(tests, code):
    results = []
    all_passed = True
    for test in tests:
        inputs = test['inputs']
        expected = test['expected_output'].strip()
        resp = run_code_api_internal(code, inputs)
        if not resp['success']:
            results.append({'passed': False, 'error': resp.get('error', 'Ошибка'), 'inputs': inputs, 'expected': expected, 'actual': 'Ошибка'})
            all_passed = False
        else:
            actual = resp['output'].strip()
            passed = (actual == expected)
            results.append({'passed': passed, 'inputs': inputs, 'expected': expected, 'actual': actual})
            if not passed:
                all_passed = False
    return {'all_passed': all_passed, 'results': results}

def check_task_api_internal(lesson_id, task_id, code):
    LESSONS = load_lessons()
    task = LESSONS[lesson_id]['tasks'][task_id]
    tests = task['tests']
    results = []
    all_passed = True
    for test in tests:
        inputs = test['inputs']
        expected = test['expected_output'].strip()
        resp = run_code_api_internal(code, inputs)
        if not resp['success']:
            results.append({'passed': False, 'error': resp.get('error', 'Ошибка'), 'inputs': inputs, 'expected': expected, 'actual': 'Ошибка'})
            all_passed = False
        else:
            actual = resp['output'].strip()
            passed = (actual == expected)
            results.append({'passed': passed, 'inputs': inputs, 'expected': expected, 'actual': actual})
            if not passed:
                all_passed = False
    return {'all_passed': all_passed, 'results': results}