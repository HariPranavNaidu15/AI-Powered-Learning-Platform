from flask import Flask, render_template, request, redirect, session
from functools import wraps
import markdown

from config import Config
from models import db, User, Course, Level, Enrollment, Result
from ai_api import ask_ai

# --------------------------------------------------
# APP SETUP
# --------------------------------------------------

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)

with app.app_context():
    db.create_all()

    # auto create admin
    admin = User.query.filter_by(username="admin").first()
    if not admin:
        admin = User(
            username="admin",
            password="admin123",
            role="admin"
        )
        db.session.add(admin)
        db.session.commit()

# --------------------------------------------------
# DECORATORS
# --------------------------------------------------

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect("/")
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            return redirect("/")

        if session.get("role") != "admin":
            return "Unauthorized"

        return f(*args, **kwargs)

    return wrapper


# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        if User.query.filter_by(username=username).first():
            return "User already exists"

        user = User(username=username, password=password)
        db.session.add(user)
        db.session.commit()

        return redirect("/")

    return render_template("register.html")


@app.route("/login", methods=["POST"])
def login():

    username = request.form["username"]
    password = request.form["password"]

    user = User.query.filter_by(
        username=username,
        password=password
    ).first()

    if user:
        session["user_id"] = user.id
        session["username"] = user.username
        session["role"] = user.role

        if user.role == "admin":
            return redirect("/admin")

        return redirect("/dashboard")

    return "Invalid Credentials"


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():

    enrollments = Enrollment.query.filter_by(
        user_id=session["user_id"]
    ).all()

    enrolled_courses = []

    for e in enrollments:
        course = Course.query.get(e.course_id)

        if not course:
            continue

        enrolled_courses.append({
            "id": course.id,
            "title": course.title,
            "current_level": e.current_level,
            "progress": e.progress
        })

    return render_template(
        "dashboard.html",
        username=session["username"],
        courses=enrolled_courses
    )


# --------------------------------------------------
# COURSES
# --------------------------------------------------

@app.route("/courses")
@login_required
def courses():

    search = request.args.get("search")

    if search:
        courses = Course.query.filter(
            Course.title.like(f"%{search}%")
        ).all()
    else:
        courses = Course.query.all()

    return render_template("courses.html", courses=courses)


@app.route("/enroll/<int:course_id>")
@login_required
def enroll(course_id):

    existing = Enrollment.query.filter_by(
        user_id=session["user_id"],
        course_id=course_id
    ).first()

    if not existing:
        enrollment = Enrollment(
            user_id=session["user_id"],
            course_id=course_id,
            current_level=1,
            progress=0
        )
        db.session.add(enrollment)
        db.session.commit()

    return redirect(f"/course/{course_id}")


# --------------------------------------------------
# LEARNING PAGE
# --------------------------------------------------

@app.route("/course/<int:course_id>")
@login_required
def view_course(course_id):

    enrollment = Enrollment.query.filter_by(
        user_id=session["user_id"],
        course_id=course_id
    ).first()

    if not enrollment:
        return redirect("/courses")

    course = Course.query.get(course_id)

    level = Level.query.filter_by(
        course_id=course_id,
        level_number=enrollment.current_level
    ).first()

    if not level:
        return redirect("/dashboard")

    prompt = f"""
    You are an expert teacher.

    Teach the topic: {level.topic}
    Subject: {course.title}

    - Simple explanation
    - Real examples
    - Step-by-step learning
    - Beginner friendly
    - End with summary
    """

    ai_content = ask_ai(prompt)

    formatted_content = markdown.markdown(
        ai_content,
        extensions=["fenced_code", "tables"]
    )

    total_levels = Level.query.filter_by(
        course_id=course_id
    ).count()

    return render_template(
        "learn.html",
        topic=level.topic,
        content=formatted_content,
        course_id=course_id,
        current_level=enrollment.current_level,
        viewing_level=enrollment.current_level,   # ⭐ FIX
        total_levels=total_levels,
        progress=enrollment.progress
)


# --------------------------------------------------
# LEVEL NAVIGATION
# --------------------------------------------------

@app.route("/next_level/<int:course_id>")
@login_required
def next_level(course_id):

    enrollment = Enrollment.query.filter_by(
        user_id=session["user_id"],
        course_id=course_id
    ).first()

    total_levels = Level.query.filter_by(
        course_id=course_id
    ).count()

    if enrollment.current_level < total_levels:
        enrollment.current_level += 1
        enrollment.progress = int(
            enrollment.current_level / total_levels * 100
        )
        db.session.commit()

    return redirect(f"/course/{course_id}")


@app.route("/previous_level/<int:course_id>")
@login_required
def previous_level(course_id):

    enrollment = Enrollment.query.filter_by(
        user_id=session["user_id"],
        course_id=course_id
    ).first()

    if enrollment.current_level > 1:
        enrollment.current_level -= 1
        db.session.commit()

    return redirect(f"/course/{course_id}")


# --------------------------------------------------
# QUIZ
# --------------------------------------------------

def get_quiz_questions(course_id):

    enrollment = Enrollment.query.filter_by(
        user_id=session["user_id"],
        course_id=course_id
    ).first()

    level = Level.query.filter_by(
        course_id=course_id,
        level_number=enrollment.current_level
    ).first()

    prompt = f"""
    Generate EXACTLY 5 MCQ questions.

    Topic: {level.topic}

    STRICT FORMAT:

    Question: text
    A) option
    B) option
    C) option
    D) option
    Answer: A

    No extra text.
    """

    raw = ask_ai(prompt)

    questions = []

    blocks = raw.split("Question:")

    for block in blocks[1:]:

        lines = block.strip().split("\n")
        question = lines[0]

        options = []
        answer = ""

        for line in lines[1:]:
            if line.startswith(("A)", "B)", "C)", "D)")):
                options.append(line.strip())
            if "Answer:" in line:
                answer = line.split(":")[1].strip()

        questions.append({
            "question": question,
            "options": options,
            "answer": answer
        })

    return questions


@app.route("/quiz/<int:course_id>", methods=["GET", "POST"])
@login_required
def quiz(course_id):

    # ---------- FIRST LOAD ----------
    if request.method == "GET":

        questions = get_quiz_questions(course_id)

        # save quiz in session
        session["quiz_questions"] = questions

        return render_template(
            "quiz.html",
            questions=questions,
            submitted=False,
            course_id=course_id
        )

    # ---------- SUBMIT QUIZ ----------
    questions = session.get("quiz_questions", [])

    if not questions:
        return redirect(f"/quiz/{course_id}")

    score = 0

    for i, q in enumerate(questions, start=1):
        if request.form.get(f"q{i}") == q["answer"]:
            score += 1

    # save result
    result = Result(
        user_id=session["user_id"],
        course_id=course_id,
        score=score
    )
    db.session.add(result)

    # ---------- LEVEL PROGRESSION ----------
    enrollment = Enrollment.query.filter_by(
        user_id=session["user_id"],
        course_id=course_id
    ).first()

    total_levels = Level.query.filter_by(
        course_id=course_id
    ).count()

    if score >= 3 and enrollment.current_level < total_levels:
        enrollment.current_level += 1
        enrollment.progress = int(
            enrollment.current_level / total_levels * 100
        )

    db.session.commit()

    # clear quiz after submit
    session.pop("quiz_questions", None)

    return render_template(
        "quiz.html",
        questions=questions,
        score=score,
        total=len(questions),
        submitted=True,
        course_id=course_id
    )

# --------------------------------------------------
# AI DOUBT SOLVER
# --------------------------------------------------

@app.route("/doubt", methods=["GET", "POST"])
@login_required
def doubt():

    answer = None

    if request.method == "POST":

        question = request.form["question"]

        prompt = f"""
        Explain clearly for a student:

        {question}
        """

        answer = ask_ai(prompt)

    return render_template("doubt.html", answer=answer)


# --------------------------------------------------
# ADMIN PANEL
# --------------------------------------------------

@app.route("/admin")
@admin_required
def admin():

    courses = Course.query.all()
    users = User.query.all()

    return render_template(
        "admin_dashboard.html",
        courses=courses,
        users=users
    )


@app.route("/admin/delete_course/<int:id>")
@admin_required
def delete_course(id):

    course = Course.query.get(id)

    if course:
        db.session.delete(course)
        db.session.commit()

    return redirect("/admin")


# --------------------------------------------------
# AI COURSE GENERATOR
# --------------------------------------------------

@app.route("/admin/ai_generate_course", methods=["GET", "POST"])
@admin_required
def ai_generate_course():

    if request.method == "POST":

        course_name = request.form["course"]

        prompt = f"""
        Create beginner-to-advanced syllabus for {course_name}.
        Give 10 topics numbered.
        """

        ai_output = ask_ai(prompt)

        topics = [
            line.split(".", 1)[1].strip()
            for line in ai_output.split("\n")
            if "." in line
        ]

        course = Course(
            title=course_name,
            description=f"AI Generated course for {course_name}"
        )

        db.session.add(course)
        db.session.commit()

        for i, topic in enumerate(topics, start=1):
            db.session.add(Level(
                course_id=course.id,
                level_number=i,
                topic=topic
            ))

        db.session.commit()

        return redirect("/admin")

    return render_template("admin_ai_course.html")


# --------------------------------------------------
@app.route("/admin/student_progress")
def student_progress():

    if session.get("role") != "admin":
        return "Unauthorized"

    data = db.session.query(
        User.username,
        Course.title,
        Enrollment.current_level,
        Enrollment.progress
    ).join(Enrollment, User.id == Enrollment.user_id)\
     .join(Course, Course.id == Enrollment.course_id)\
     .all()

    return render_template(
        "admin_progress.html",
        records=data
    )
if __name__ == "__main__":
    app.run(debug=True)