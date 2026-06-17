# app/models/user.py
from datetime import datetime, date

from flask import url_for
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app import db
import json

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    points = db.Column(db.Integer, default=10)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_tasks = db.Column(db.Text, default='[]')
    purchased_lessons = db.Column(db.Text, default='["1"]')
    lesson_progress = db.Column(db.Text, default='{}')
    avatar = db.Column(db.String(200), default=None)
    friends = db.Column(db.Text, default='[]')
    friend_requests_received = db.Column(db.Text, default='[]')
    friend_requests_sent = db.Column(db.Text, default='[]')
    rating_points = db.Column(db.Integer, default=0)
    daily_streak = db.Column(db.Integer, default=0)
    last_login_date = db.Column(db.String(10), default='')
    quiz_attempts = db.Column(db.Text, default='{}')
    purchased_hints = db.Column(db.Text, default='[]')
    olympiad_solved = db.Column(db.Text, default='{}')
    olympiad_attempts = db.Column(db.Text, default='{}')
    olympiad_solutions = db.Column(db.Text, default='{}')
    raid_solved = db.Column(db.Text, default='{}')
    raid_attempts = db.Column(db.Text, default='{}')
    achievements = db.Column(db.Text, default='{}')

    def get_olymp_solved(self):
        import json
        return json.loads(self.olympiad_solved)

    def mark_olymp_solved(self, task_id, total_attempts, code):
        import json
        data = self.get_olymp_solved()
        first_time = task_id not in data
        data[task_id] = {'attempts': total_attempts, 'first_try': total_attempts == 1}
        self.olympiad_solved = json.dumps(data)
        self.olympiad_solutions = json.dumps({**json.loads(self.olympiad_solutions), task_id: code})
        return first_time

    def get_olymp_attempts(self):
        import json
        return json.loads(self.olympiad_attempts)

    def increment_olymp_attempt(self, task_id):
        import json
        data = self.get_olymp_attempts()
        data[task_id] = data.get(task_id, 0) + 1
        self.olympiad_attempts = json.dumps(data)

    def get_olymp_solution(self, task_id):
        return json.loads(self.olympiad_solutions).get(task_id)

    def get_avatar_url(self):
        if self.avatar:
            return url_for('static', filename=f'avatars/{self.avatar}')
        return url_for('static', filename='default_avatar.png')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def get_completed_tasks(self):
        return json.loads(self.completed_tasks)

    def add_completed_task(self, task_id):
        tasks = self.get_completed_tasks()
        if task_id not in tasks:
            tasks.append(task_id)
            self.completed_tasks = json.dumps(tasks)
            self.update_lesson_progress()
            return True
        return False

    def has_completed_task(self, task_id):
        tasks = self.get_completed_tasks()
        return task_id in tasks

    def get_purchased_lessons(self):
        return json.loads(self.purchased_lessons)

    def add_purchased_lesson(self, lesson_id):
        lessons = self.get_purchased_lessons()
        if lesson_id not in lessons:
            lessons.append(lesson_id)
            self.purchased_lessons = json.dumps(lessons)
            return True
        return False

    def has_purchased_lesson(self, lesson_id):
        lessons = self.get_purchased_lessons()
        return lesson_id in lessons

    def get_lesson_progress(self):
        return json.loads(self.lesson_progress)

    def update_lesson_progress(self):
        from app.utils.code_runner import load_lessons
        LESSONS = load_lessons()
        progress_data = {}
        for lesson_id in LESSONS.keys():
            if lesson_id not in self.get_purchased_lessons():
                continue
            lesson_tasks = []
            completed_tasks = self.get_completed_tasks()
            for task_id in LESSONS[lesson_id]['tasks'].keys():
                task_key = f"lesson{lesson_id}_{task_id}"
                if task_key in completed_tasks:
                    lesson_tasks.append(task_key)
            quiz_key = f"lesson{lesson_id}_quiz"
            if quiz_key in completed_tasks:
                lesson_tasks.append('quiz')
            has_matching = 'matching' in LESSONS[lesson_id]
            matching_key = f"lesson{lesson_id}_matching"
            if has_matching and matching_key in completed_tasks:
                lesson_tasks.append('matching')
            has_legendary = 'legendary' in LESSONS[lesson_id]
            legendary_completed = 0
            if has_legendary:
                speed_key = f"lesson{lesson_id}_legendary_speed"
                cards_key = f"lesson{lesson_id}_legendary_cards"
                if speed_key in completed_tasks:
                    lesson_tasks.append(speed_key)
                    legendary_completed += 1
                if cards_key in completed_tasks:
                    lesson_tasks.append(cards_key)
                    legendary_completed += 1
            base_total = len(LESSONS[lesson_id]['tasks']) + 1 + (1 if has_matching else 0)
            base_completed = len(lesson_tasks) - legendary_completed
            if base_total > 0 and base_completed >= base_total:
                progress = 100 + (legendary_completed * 10)
                progress = min(120, progress)
            elif base_total > 0:
                progress = min(100, (base_completed / base_total) * 100)
            else:
                progress = 0
            total_tasks = base_total + (2 if has_legendary else 0)
            completed = base_completed + legendary_completed
            progress_data[lesson_id] = {'completed': completed, 'total': total_tasks, 'progress': progress}
        self.lesson_progress = json.dumps(progress_data)
        return progress_data

    def get_friends(self):
        return json.loads(self.friends)

    def add_friend(self, user_id):
        friends = self.get_friends()
        if user_id not in friends:
            friends.append(user_id)
            self.friends = json.dumps(friends)
            return True
        return False

    def remove_friend(self, user_id):
        friends = self.get_friends()
        if user_id in friends:
            friends.remove(user_id)
            self.friends = json.dumps(friends)
            return True
        return False

    def get_friend_requests_received(self):
        return json.loads(self.friend_requests_received)

    def add_friend_request_received(self, user_id):
        reqs = self.get_friend_requests_received()
        if user_id not in reqs:
            reqs.append(user_id)
            self.friend_requests_received = json.dumps(reqs)
            return True
        return False

    def remove_friend_request_received(self, user_id):
        reqs = self.get_friend_requests_received()
        if user_id in reqs:
            reqs.remove(user_id)
            self.friend_requests_received = json.dumps(reqs)
            return True
        return False

    def get_friend_requests_sent(self):
        return json.loads(self.friend_requests_sent)

    def add_friend_request_sent(self, user_id):
        reqs = self.get_friend_requests_sent()
        if user_id not in reqs:
            reqs.append(user_id)
            self.friend_requests_sent = json.dumps(reqs)
            return True
        return False

    def remove_friend_request_sent(self, user_id):
        reqs = self.get_friend_requests_sent()
        if user_id in reqs:
            reqs.remove(user_id)
            self.friend_requests_sent = json.dumps(reqs)
            return True
        return False

    def get_quiz_attempts(self):
        return json.loads(self.quiz_attempts)

    def has_taken_quiz(self, lesson_id):
        attempts = self.get_quiz_attempts()
        return str(lesson_id) in attempts

    def mark_quiz_taken(self, lesson_id):
        attempts = self.get_quiz_attempts()
        attempts[str(lesson_id)] = True
        self.quiz_attempts = json.dumps(attempts)

    def get_purchased_hints(self):
        return json.loads(self.purchased_hints)

    def add_purchased_hint(self, task_key):
        hints = self.get_purchased_hints()
        if task_key not in hints:
            hints.append(task_key)
            self.purchased_hints = json.dumps(hints)
            return True
        return False

    def has_purchased_hint(self, task_key):
        return task_key in self.get_purchased_hints()

    @property
    def total_rating(self):
        return self.rating_points

    def get_raid_solved(self):
        return json.loads(self.raid_solved or '{}')

    def set_raid_solved(self, raid_id, info):
        data = self.get_raid_solved()
        data[raid_id] = info
        self.raid_solved = json.dumps(data)

    def get_raid_attempts(self):
        return json.loads(self.raid_attempts or '{}')

    def increment_raid_attempts(self, raid_id):
        data = self.get_raid_attempts()
        data[raid_id] = data.get(raid_id, 0) + 1
        self.raid_attempts = json.dumps(data)

    def get_achievements_dict(self):
        return json.loads(self.achievements or '{}')

    def claim_achievement(self, achievement_id):
        data = self.get_achievements_dict()
        data[achievement_id] = {'claimed': True}
        self.achievements = json.dumps(data)


class RaidRoom(db.Model):
    __tablename__ = 'raid_room'
    id = db.Column(db.Integer, primary_key=True)
    raid_id = db.Column(db.String(50), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    code = db.Column(db.Text, default='')
    status = db.Column(db.String(20), default='waiting')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class RaidParticipant(db.Model):
    __tablename__ = 'raid_participant'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('raid_room.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)


class RaidInvitation(db.Model):
    __tablename__ = 'raid_invitation'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('raid_room.id'), nullable=False)
    from_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    to_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default='pending')