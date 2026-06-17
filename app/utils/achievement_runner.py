import json, os

ACHIEVEMENTS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'achievements.json')
ACHIEVEMENTS_CACHE = None


def load_achievements():
    global ACHIEVEMENTS_CACHE
    if ACHIEVEMENTS_CACHE is not None:
        return ACHIEVEMENTS_CACHE
    if not os.path.exists(ACHIEVEMENTS_FILE):
        ACHIEVEMENTS_CACHE = {'achievements': []}
        return ACHIEVEMENTS_CACHE
    with open(ACHIEVEMENTS_FILE, 'r', encoding='utf-8') as f:
        ACHIEVEMENTS_CACHE = json.load(f)
    return ACHIEVEMENTS_CACHE


def save_achievements(data):
    global ACHIEVEMENTS_CACHE
    ACHIEVEMENTS_CACHE = data
    with open(ACHIEVEMENTS_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def invalidate_achievement_cache():
    global ACHIEVEMENTS_CACHE
    ACHIEVEMENTS_CACHE = None


def check_condition(user, condition):
    import json
    ctype = condition['type']
    value = condition['value']
    if ctype == 'lesson_complete_100':
        lesson_id = str(value)
        progress = json.loads(user.lesson_progress)
        lp = progress.get(lesson_id)
        return lp is not None and lp.get('progress', 0) >= 100
    elif ctype == 'lessons_completed':
        progress = json.loads(user.lesson_progress)
        count = sum(1 for lp in progress.values() if lp.get('progress', 0) >= 100)
        return count >= value
    elif ctype == 'olympiad_solved':
        solved = user.get_olymp_solved()
        return len(solved) >= value
    elif ctype == 'raids_solved':
        solved = user.get_raid_solved()
        return len(solved) >= value
    elif ctype == 'rating':
        return user.rating_points >= value
    elif ctype == 'coins':
        return user.points >= value
    return False


def get_user_achievements(user):
    data = load_achievements()
    user_ach = json.loads(user.achievements) if user.achievements else {}
    results = []
    for ach in data.get('achievements', []):
        cond_met = check_condition(user, ach['condition'])
        claimed = ach['id'] in user_ach and user_ach[ach['id']].get('claimed')
        status = 'claimed' if claimed else ('unlocked' if cond_met else 'locked')
        results.append({
            'id': ach['id'],
            'title': ach['title'],
            'description': ach['description'],
            'icon': ach['icon'],
            'reward': ach['reward'],
            'status': status,
            'condition': ach['condition']
        })
    return results
