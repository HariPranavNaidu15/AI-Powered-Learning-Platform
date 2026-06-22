from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(100))

    role = db.Column(db.String(20), default="student")

class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200))
    description = db.Column(db.String(500))

    subject_type = db.Column(db.String(100))  
    # Example:
    # Programming
    # Science
    # Mathematics
    # Humanities
    # Interview Prep

class Level(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer)
    level_number = db.Column(db.Integer)
    topic = db.Column(db.String(200))

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    level_id = db.Column(db.Integer)
    question = db.Column(db.String(300))
    option_a = db.Column(db.String(200))
    option_b = db.Column(db.String(200))
    option_c = db.Column(db.String(200))
    correct = db.Column(db.String(1))

class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    course_id = db.Column(db.Integer)
    current_level = db.Column(db.Integer, default=1)
    progress = db.Column(db.Integer, default=0)

class Result(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey('user.id')
    )

    course_id = db.Column(
        db.Integer,
        db.ForeignKey('course.id')
    )

    score = db.Column(db.Integer)
    