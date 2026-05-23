import json
import os
import uuid
import base64
import secrets
import hashlib
from datetime import datetime, timedelta, date
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, abort  # type: ignore
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.utils import secure_filename

import models
from services.classification import classify_image
from services.gamification import EVENT_POINTS, badges_for_points, default_weekly_challenges
from services.analytics import impact_from_category_counts
from services import admin_service


APP_ROOT = os.path.dirname(os.path.abspath(__file__))


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder=os.path.join(APP_ROOT, "templates"),
        static_folder=os.path.join(APP_ROOT, "static"),
    )

    # Load environment variables from .env (optional).
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except Exception:
        pass

    app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-only-secret-change-me")

    # Upload configuration
    app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_UPLOAD_BYTES", 5 * 1024 * 1024))
    app.config["UPLOAD_EXTENSIONS"] = {"png", "jpg", "jpeg", "gif", "webp"}

    static_upload_folder = os.path.join(app.static_folder, "uploads")
    os.makedirs(static_upload_folder, exist_ok=True)

    return app


app = create_app()
auth_bcrypt = Bcrypt(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id: str):
    # Flask-Login provides string ids; our model expects int.
    try:
        return models.get_user_by_id(int(user_id))
    except Exception:
        return None


def validate_email(email: str) -> bool:
    return "@" in email and "." in email and len(email) >= 6


def validate_password(password: str) -> bool:
    return isinstance(password, str) and len(password) >= 8


def admin_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(*args, **kwargs):
        if getattr(current_user, "role", None) != "admin":
            abort(403)
        return view_func(*args, **kwargs)

    return wrapper


def normal_user_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(*args, **kwargs):
        if getattr(current_user, "role", None) == "admin":
            return redirect(url_for("admin_dashboard"))
        return view_func(*args, **kwargs)

    return wrapper


def ensure_default_admin():
    # Create default admin if missing.
    try:
        admin = models.get_user_by_username("admin")
        if admin:
            return
        hashed = auth_bcrypt.generate_password_hash("Admin@123").decode("utf-8")
        # Use placeholder admin email; keep schema unique on email if you add it.
        models.create_user(
            username="admin",
            email=os.getenv("ADMIN_EMAIL", "admin@smartvision.local"),
            password_hash=hashed,
            role="admin",
        )
    except Exception as e:
        # Avoid crashing server startup before the user runs the SQL schema.
        print(f"[SmartVision] Default admin not created (DB not ready?): {e}")


ensure_default_admin()


def week_range_for(day: date):
    start = day - timedelta(days=day.weekday())
    end = start + timedelta(days=6)
    return start, end


def ensure_seed_data():
    try:
        models.seed_learning_content()
        models.seed_quiz_questions()
        start_date, end_date = week_range_for(date.today())
        existing = models.get_challenges_in_range(start_date=start_date, end_date=end_date)
        if not existing:
            for challenge in default_weekly_challenges(start_date):
                models.create_challenge(
                    title=challenge["title"],
                    description=challenge["description"],
                    target=challenge["target"],
                    reward_points=challenge["reward_points"],
                    start_date=start_date,
                    end_date=end_date,
                    challenge_type=challenge["challenge_type"],
                    target_category=challenge["target_category"],
                )
    except Exception as exc:
        print(f"[SmartVision] Seed skipped: {exc}")


def update_user_activity_and_points(user_id: int, event_key: str, category: str = ""):
    today = date.today()
    stats = models.get_or_create_user_stats(user_id=user_id)
    last_date = stats["last_activity_date"]
    if last_date is None:
        new_streak = 1
    elif last_date == today:
        new_streak = int(stats["streak"])
    elif (today - last_date).days == 1:
        new_streak = int(stats["streak"]) + 1
    else:
        new_streak = 1

    points_delta = EVENT_POINTS.get(event_key, 0)
    models.update_user_stats(
        user_id=user_id,
        points_delta=points_delta,
        streak=new_streak,
        last_activity_date=today,
    )

    challenges = models.get_user_challenges(user_id=user_id, on_date=today)
    notifications = []
    for challenge in challenges:
        challenge_type = challenge["challenge_type"]
        should_increment = (
            (challenge_type == "scan" and event_key in ("upload", "scan"))
            or (challenge_type == "recycle_category" and event_key == "recycle" and category == challenge["target_category"])
        )
        if should_increment and not challenge["completed"]:
            models.upsert_user_challenge_progress(
                user_id=user_id,
                challenge_id=challenge["challenge_id"],
                progress_delta=1,
            )
    refreshed = models.get_user_challenges(user_id=user_id, on_date=today)
    for challenge in refreshed:
        if int(challenge["completed"]) == 0 and int(challenge["progress"]) >= int(challenge["target"]):
            models.mark_user_challenge_completed(user_id=user_id, challenge_id=challenge["challenge_id"])
            models.update_user_stats(
                user_id=user_id,
                points_delta=EVENT_POINTS["challenge_complete"],
                streak=new_streak,
                last_activity_date=today,
            )
            notifications.append(f"Challenge completed: {challenge['title']} (+{EVENT_POINTS['challenge_complete']} pts)")
    return notifications


def build_dashboard_context(user_id: int):
    today = date.today()
    overview = models.get_user_overview(user_id=user_id)
    stats = models.get_or_create_user_stats(user_id=user_id)
    challenges = models.get_user_challenges(user_id=user_id, on_date=today)
    leaderboard = models.get_leaderboard(limit=10)
    badges = badges_for_points(int(stats["points"]))
    impact = impact_from_category_counts(overview["waste_distribution"])
    return {
        "overview": overview,
        "stats": stats,
        "badges": badges,
        "challenges": challenges,
        "leaderboard": leaderboard,
        "impact": impact,
    }


ensure_seed_data()


@app.route("/")
@login_required
@normal_user_required
def home():
    context = build_dashboard_context(int(current_user.id))
    return render_template("dashboard.html", **context)


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not username or len(username) < 3:
            flash("Username must be at least 3 characters.", "danger")
            return render_template("register.html")
        if not validate_email(email):
            flash("Please enter a valid email address.", "danger")
            return render_template("register.html")
        if not validate_password(password):
            flash("Password must be at least 8 characters.", "danger")
            return render_template("register.html")

        if models.get_user_by_email(email):
            flash("An account with this email already exists.", "danger")
            return render_template("register.html")

        password_hash = auth_bcrypt.generate_password_hash(password).decode("utf-8")
        try:
            models.create_user(username=username, email=email, password_hash=password_hash, role="user")
        except Exception as e:
            flash(f"Registration failed: {e}", "danger")
            return render_template("register.html")

        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    # Ensure admin bootstrap is retried after DB schema is created.
    ensure_default_admin()

    if current_user.is_authenticated:
        if getattr(current_user, "role", None) == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("home"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        # Support login by either email or username for easier admin access.
        user_row = models.get_user_by_email(email)
        if not user_row and "@" not in email:
            user_row = models.get_user_by_username(email)
        if not user_row:
            flash("Invalid email or password.", "danger")
            return render_template("login.html")

        if int(user_row.get("is_active", 1)) == 0:
            flash("This account is disabled. Contact an administrator.", "danger")
            return render_template("login.html")

        if not auth_bcrypt.check_password_hash(user_row["password"], password):
            flash("Invalid email or password.", "danger")
            return render_template("login.html")

        user_obj = models.User(
            id=user_row["id"],
            username=user_row["username"],
            email=user_row["email"],
            role=user_row["role"],
        )
        login_user(user_obj)
        flash("Logged in successfully.", "success")
        if user_obj.role == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("home"))

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out.", "success")
    return redirect(url_for("login"))


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user_row = models.get_user_by_email(email) if email else None

        # Avoid user enumeration: same message regardless of existence.
        if user_row:
            token = secrets.token_urlsafe(32)
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
            expires_at = datetime.utcnow() + timedelta(hours=1)
            models.create_password_reset_token(user_id=user_row["id"], token_hash=token_hash, expires_at=expires_at)

            reset_url = url_for("reset_password", _external=True) + "?token=" + token
            # Replace this with real email sending in production.
            print(f"[SmartVision] Password reset link for {email}: {reset_url}")

        flash("If your account exists, a reset link has been sent (check server logs locally).", "success")
        return redirect(url_for("login"))

    return render_template("forgot_password.html")


@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    if request.method == "GET":
        token = request.args.get("token", "")
        return render_template("reset_password.html", token=token)

    token = request.form.get("token", "").strip()
    new_password = request.form.get("new_password", "")

    if not token:
        flash("Missing reset token.", "danger")
        return redirect(url_for("forgot_password"))
    if not validate_password(new_password):
        flash("Password must be at least 8 characters.", "danger")
        return render_template("reset_password.html", token=token)

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    token_row = models.get_valid_password_reset_token(token_hash=token_hash)
    if not token_row:
        flash("Invalid or expired reset token.", "danger")
        return render_template("reset_password.html", token=token)

    models.update_user_password(user_id=token_row["user_id"], password_hash=auth_bcrypt.generate_password_hash(new_password).decode("utf-8"))
    models.mark_password_reset_token_used(token_hash=token_hash)
    flash("Password updated. Please log in.", "success")
    return redirect(url_for("login"))


def allowed_upload(file_storage) -> bool:
    if not file_storage or not file_storage.filename:
        return False
    ext = file_storage.filename.rsplit(".", 1)[-1].lower()
    return ext in app.config["UPLOAD_EXTENSIONS"]


@app.route("/upload", methods=["GET", "POST"])
@login_required
@normal_user_required
def upload():
    if request.method == "POST":
        if "image" not in request.files:
            flash("Please upload an image file.", "danger")
            return redirect(url_for("upload"))

        file = request.files["image"]
        if not allowed_upload(file):
            flash("Unsupported file type. Use png/jpg/jpeg/gif/webp.", "danger")
            return redirect(url_for("upload"))

        ext = file.filename.rsplit(".", 1)[-1].lower()
        filename = secure_filename(f"{uuid.uuid4().hex}.{ext}")
        # Store relative path in DB.
        image_path = os.path.join("uploads", filename).replace("\\", "/")
        abs_path = os.path.join(app.static_folder, image_path)
        file.save(abs_path)

        image_id = models.create_waste_image(user_id=int(current_user.id), image_path=image_path)

        category, confidence, recommendation = classify_image(abs_path)
        models.create_classification(
            image_id=image_id,
            category=category,
            confidence=float(confidence),
            recommendation=recommendation,
        )

        notifications = update_user_activity_and_points(
            user_id=int(current_user.id),
            event_key="upload",
            category=category,
        )
        for note in notifications:
            flash(note, "success")
        flash(f"Upload rewarded: +{EVENT_POINTS['upload']} points", "success")
        return redirect(url_for("result", image_id=image_id))

    return render_template("upload.html")


@app.route("/result")
@login_required
@normal_user_required
def result():
    try:
        image_id = int(request.args.get("image_id", "0"))
    except ValueError:
        image_id = 0
    if not image_id:
        flash("Missing result image.", "danger")
        return redirect(url_for("home"))

    row = models.get_image_with_latest_classification(image_id=image_id, user_id=int(current_user.id))
    if not row:
        flash("Result not found.", "danger")
        return redirect(url_for("home"))

    # row["image_path"] is like uploads/<filename>
    return render_template("result.html", image=row)


@app.route("/history")
@login_required
@normal_user_required
def history():
    items = models.get_user_history(user_id=int(current_user.id))
    return render_template("history.html", items=items)


@app.route("/recycle-action", methods=["POST"])
@login_required
@normal_user_required
def recycle_action():
    category = request.form.get("category", "Plastic").strip() or "Plastic"
    models.create_recycle_action(user_id=int(current_user.id), category=category, points_awarded=EVENT_POINTS["recycle"])
    notifications = update_user_activity_and_points(
        user_id=int(current_user.id),
        event_key="recycle",
        category=category,
    )
    flash(f"Recycling action recorded: +{EVENT_POINTS['recycle']} points", "success")
    for note in notifications:
        flash(note, "success")
    return redirect(url_for("home"))


@app.route("/analytics/user")
@login_required
@normal_user_required
def user_analytics():
    overview = models.get_user_overview(user_id=int(current_user.id))
    impact = impact_from_category_counts(overview["waste_distribution"])
    return jsonify(
        {
            "uploads": overview["total_uploads"],
            "distribution": overview["waste_distribution"],
            "weekly_activity": overview["weekly_activity"],
            "recycling_rate": overview["recycling_rate"],
            "impact": impact,
        }
    )


@app.route("/analytics/global")
@login_required
def global_analytics():
    if getattr(current_user, "role", None) not in ("admin", "user"):
        return jsonify({"error": "Unauthorized"}), 403
    overview = models.get_global_overview()
    impact = impact_from_category_counts(overview["waste_distribution"])
    return jsonify(
        {
            "uploads": overview["total_uploads"],
            "distribution": overview["waste_distribution"],
            "weekly_activity": overview["weekly_activity"],
            "recycling_rate": overview["recycling_rate"],
            "impact": impact,
        }
    )


@app.route("/scan")
@login_required
@normal_user_required
def scan():
    return render_template("scan.html")


@app.route("/scan-realtime", methods=["POST"])
@login_required
@normal_user_required
def scan_realtime():
    payload = request.get_json(silent=True) or {}
    image_data = payload.get("image", "")
    if not image_data.startswith("data:image/"):
        return jsonify({"error": "Invalid frame data"}), 400
    try:
        _, encoded = image_data.split(",", 1)
        raw = base64.b64decode(encoded)
    except Exception:
        return jsonify({"error": "Invalid frame encoding"}), 400

    filename = f"{uuid.uuid4().hex}.jpg"
    image_path = os.path.join("uploads", filename).replace("\\", "/")
    abs_path = os.path.join(app.static_folder, image_path)
    with open(abs_path, "wb") as frame_file:
        frame_file.write(raw)

    image_id = models.create_waste_image(user_id=int(current_user.id), image_path=image_path)
    category, confidence, recommendation = classify_image(abs_path)
    models.create_classification(
        image_id=image_id,
        category=category,
        confidence=float(confidence),
        recommendation=recommendation,
    )
    notifications = update_user_activity_and_points(
        user_id=int(current_user.id),
        event_key="scan",
        category=category,
    )
    return jsonify(
        {
            "category": category,
            "confidence": confidence,
            "recommendation": recommendation,
            "image_id": image_id,
            "notifications": notifications,
        }
    )


@app.route("/learning")
@login_required
@normal_user_required
def learning():
    categories = models.get_learning_categories()
    content = models.get_learning_content()
    return render_template("learning.html", categories=categories, content=content, selected_category=None)


@app.route("/learning/<category>")
@login_required
@normal_user_required
def learning_category(category: str):
    categories = models.get_learning_categories()
    content = models.get_learning_content(category=category)
    return render_template("learning.html", categories=categories, content=content, selected_category=category)


@app.route("/quiz", methods=["GET", "POST"])
@login_required
@normal_user_required
def quiz():
    if request.method == "POST":
        try:
            submitted = json.loads(request.form.get("answers_json", "{}"))
        except json.JSONDecodeError:
            submitted = {}
        question_ids = [int(qid) for qid in submitted.keys() if str(qid).isdigit()]
        answer_map = models.get_quiz_answer_map(question_ids=question_ids)
        score = 0
        total = len(answer_map)
        for qid, correct in answer_map.items():
            answer = submitted.get(str(qid), "")
            if answer == correct:
                score += 1
        if score == total and total > 0:
            notifications = update_user_activity_and_points(
                user_id=int(current_user.id),
                event_key="challenge_complete",
            )
            for note in notifications:
                flash(note, "success")
        flash(f"Quiz completed. Score: {score}/{total}", "success")
        return redirect(url_for("quiz"))

    category = request.args.get("category")
    questions = models.get_quiz_questions(category=category)
    categories = models.get_learning_categories()
    parsed_questions = []
    for row in questions:
        options = json.loads(row["options"]) if isinstance(row["options"], str) else row["options"]
        parsed_questions.append(
            {
                "id": row["id"],
                "question": row["question"],
                "options": options,
                "category": row["category"],
            }
        )
    return render_template("quiz.html", categories=categories, questions=parsed_questions, selected_category=category)


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    metrics = admin_service.admin_dashboard_data()
    return render_template("admin/dashboard.html", metrics=metrics)


@app.route("/admin/users", methods=["GET", "POST"])
@admin_required
def admin_users():
    if request.method == "POST":
        user_id = int(request.form.get("user_id", "0"))
        action = request.form.get("action", "role")
        if action == "role":
            new_role = request.form.get("role", "user")
            if new_role not in ("admin", "user"):
                flash("Invalid role.", "danger")
            elif user_id == int(current_user.id) and new_role != "admin":
                flash("You cannot demote yourself from admin.", "warning")
            else:
                models.set_user_role(user_id=user_id, role=new_role)
                flash("User role updated.", "success")
        elif action == "reset_points":
            models.reset_user_points(user_id=user_id)
            flash("User points reset.", "success")
        elif action == "toggle_active":
            is_active = request.form.get("is_active", "1") == "1"
            if user_id == int(current_user.id) and not is_active:
                flash("You cannot disable your own admin account.", "warning")
            else:
                models.set_user_active(user_id=user_id, is_active=is_active)
                flash("User account status updated.", "success")
        return redirect(url_for("admin_users"))

    users = models.list_users_with_stats()
    return render_template("admin/manage_users.html", users=users)


@app.route("/admin/classifications")
@admin_required
def admin_classifications():
    filters = {
        "category": request.args.get("category", "").strip(),
        "username": request.args.get("username", "").strip(),
        "start_date": request.args.get("start_date", "").strip(),
        "end_date": request.args.get("end_date", "").strip(),
    }
    rows = admin_service.filtered_classifications(filters)
    categories = sorted({row["category"] for row in rows})
    users = sorted({row["user_name"] for row in rows})
    return render_template("admin/view_classifications.html", rows=rows, filters=filters, categories=categories, users=users)


@app.route("/admin/challenges")
@admin_required
def admin_challenges():
    challenges = models.list_challenges()
    return render_template("admin/challenges.html", challenges=challenges)


@app.route("/admin/challenges/create", methods=["GET", "POST"])
@admin_required
def admin_challenges_create():
    if request.method == "POST":
        admin_service.create_challenge_from_form(request.form)
        flash("Challenge created.", "success")
        return redirect(url_for("admin_challenges"))
    return render_template("admin/challenge_form.html", challenge=None, mode="create")


@app.route("/admin/challenges/edit/<int:challenge_id>", methods=["GET", "POST"])
@admin_required
def admin_challenges_edit(challenge_id: int):
    challenge = models.get_challenge_by_id(challenge_id=challenge_id)
    if not challenge:
        flash("Challenge not found.", "danger")
        return redirect(url_for("admin_challenges"))
    if request.method == "POST":
        admin_service.update_challenge_from_form(challenge_id, request.form)
        flash("Challenge updated.", "success")
        return redirect(url_for("admin_challenges"))
    return render_template("admin/challenge_form.html", challenge=challenge, mode="edit")


@app.route("/admin/challenges/delete/<int:challenge_id>", methods=["POST"])
@admin_required
def admin_challenges_delete(challenge_id: int):
    models.delete_challenge(challenge_id=challenge_id)
    flash("Challenge deleted.", "success")
    return redirect(url_for("admin_challenges"))


@app.route("/admin/learning")
@admin_required
def admin_learning():
    content = models.get_learning_content()
    return render_template("admin/learning.html", content=content)


@app.route("/admin/learning/create", methods=["GET", "POST"])
@admin_required
def admin_learning_create():
    if request.method == "POST":
        admin_service.create_learning_content_from_form(request.form)
        flash("Learning content created.", "success")
        return redirect(url_for("admin_learning"))
    return render_template("admin/learning_form.html", item=None, mode="create")


@app.route("/admin/learning/edit/<int:content_id>", methods=["GET", "POST"])
@admin_required
def admin_learning_edit(content_id: int):
    item = models.get_learning_content_by_id(content_id=content_id)
    if not item:
        flash("Learning item not found.", "danger")
        return redirect(url_for("admin_learning"))
    if request.method == "POST":
        admin_service.update_learning_content_from_form(content_id, request.form)
        flash("Learning content updated.", "success")
        return redirect(url_for("admin_learning"))
    return render_template("admin/learning_form.html", item=item, mode="edit")


@app.route("/admin/learning/delete/<int:content_id>", methods=["POST"])
@admin_required
def admin_learning_delete(content_id: int):
    models.delete_learning_content(content_id=content_id)
    flash("Learning content deleted.", "success")
    return redirect(url_for("admin_learning"))


@app.route("/admin/quiz/manage", methods=["GET", "POST"])
@admin_required
def admin_quiz_manage():
    if request.method == "POST":
        admin_service.create_quiz_question_from_form(request.form)
        flash("Quiz question created.", "success")
        return redirect(url_for("admin_quiz_manage"))
    questions = models.list_quiz_questions_for_admin()
    return render_template("admin/quiz_manage.html", questions=questions)


@app.route("/admin/quiz/delete/<int:question_id>", methods=["POST"])
@admin_required
def admin_quiz_delete(question_id: int):
    models.delete_quiz_question(question_id=question_id)
    flash("Quiz question deleted.", "success")
    return redirect(url_for("admin_quiz_manage"))


@app.route("/admin/analytics")
@admin_required
def admin_analytics():
    metrics = admin_service.admin_dashboard_data()
    leaderboard = models.get_leaderboard(limit=10)
    return render_template("admin/analytics.html", metrics=metrics, leaderboard=leaderboard)


@app.route("/admin/analytics/data")
@admin_required
def admin_analytics_data():
    metrics = admin_service.admin_dashboard_data()
    return jsonify(
        {
            "waste_distribution": metrics["waste_distribution"],
            "upload_trends": metrics["upload_trends"],
            "engagement_trends": metrics["engagement_trends"],
        }
    )


if __name__ == "__main__":
    # Local run: FLASK_DEBUG=1 flask run --app app.py
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=bool(os.getenv("FLASK_DEBUG")))

