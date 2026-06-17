import json
from app.utils.code_runner import run_olymp_tests

RAID_CACHE = None

def load_raids():
    global RAID_CACHE
    if RAID_CACHE is None:
        with open('raids.json', 'r', encoding='utf-8') as f:
            RAID_CACHE = json.load(f)
    return RAID_CACHE

def invalidate_raid_cache():
    global RAID_CACHE
    RAID_CACHE = None

def save_raids(data):
    with open('raids.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    invalidate_raid_cache()

def run_raid_tests(tests, code):
    return run_olymp_tests(tests, code)
