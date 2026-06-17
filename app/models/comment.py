from datetime import datetime
from app import db

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    task_key = db.Column(db.String(100), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    likes = db.Column(db.Integer, default=0)
    dislikes = db.Column(db.Integer, default=0)

    def to_dict(self):
        return {
            'id': self.id,
            'task_key': self.task_key,
            'user_id': self.user_id,
            'text': self.text,
            'created_at': self.created_at.isoformat(),
            'likes': self.likes,
            'dislikes': self.dislikes,
        }

class CommentReaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    comment_id = db.Column(db.Integer, db.ForeignKey('comment.id'), nullable=False)
    reaction = db.Column(db.String(10), nullable=False)  # 'like' or 'dislike'

    __table_args__ = (db.UniqueConstraint('user_id', 'comment_id', name='uq_user_comment'),)

class CommentReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    comment_id = db.Column(db.Integer, db.ForeignKey('comment.id'), nullable=False)
    reporter_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    reason = db.Column(db.String(100), nullable=False)
    custom_text = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default='pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class LessonChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column(db.Integer, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('lesson_chat_message.id'), nullable=True)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref=db.backref('chat_messages', lazy='dynamic'))
    replies = db.relationship('LessonChatMessage', backref=db.backref('parent', remote_side=[id]), lazy='dynamic')

    def to_dict(self, current_user_id=None):
        from app.models.comment import ChatMessageReaction
        from app.models.user import User
        likes = ChatMessageReaction.query.filter_by(message_id=self.id, reaction='like').count()
        dislikes = ChatMessageReaction.query.filter_by(message_id=self.id, reaction='dislike').count()
        user_reaction = None
        if current_user_id:
            r = ChatMessageReaction.query.filter_by(message_id=self.id, user_id=current_user_id).first()
            if r:
                user_reaction = r.reaction
        u = User.query.get(self.user_id)
        return {
            'id': self.id,
            'lesson_id': self.lesson_id,
            'user_id': self.user_id,
            'username': u.username if u else 'Unknown',
            'avatar_url': u.get_avatar_url() if u else '',
            'parent_id': self.parent_id,
            'text': self.text,
            'created_at': self.created_at.isoformat(),
            'likes': likes,
            'dislikes': dislikes,
            'user_reaction': user_reaction,
            'reply_count': self.replies.count(),
        }

class ChatMessageReaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    message_id = db.Column(db.Integer, db.ForeignKey('lesson_chat_message.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    reaction = db.Column(db.String(10), nullable=False)
    __table_args__ = (db.UniqueConstraint('message_id', 'user_id', name='unique_chat_reaction'),)

class ChatMessageReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    message_id = db.Column(db.Integer, db.ForeignKey('lesson_chat_message.id'), nullable=False)
    reporter_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    reason = db.Column(db.String(100), nullable=False)
    custom_text = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default='pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
