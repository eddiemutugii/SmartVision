import os
import hashlib
import datetime as dt
from typing import Optional, List, Dict, Any, Tuple

import mysql.connector
from flask_login import UserMixin


class User(UserMixin):
    def __init__(self, id: int, username: str, email: str, role: str):
        self.id = id
        self.username = username
        self.email = email
        self.role = role


def get_db_config() -> Dict[str, str]:
    # Placeholder credentials (override via environment variables).
    return {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", "Mutugithe2_"),
        "database": os.getenv("MYSQL_DATABASE", "wastesort_db"),
    }


def get_connection():
    cfg = get_db_config()
    return mysql.connector.connect(**cfg)


def _cursor(dictionary: bool = True):
    conn = get_connection()
    cur = conn.cursor(dictionary=dictionary)
    return conn, cur


def _users_has_is_active_column() -> bool:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'users'
              AND COLUMN_NAME = 'is_active'
            """
        )
        return int(cur.fetchone()["cnt"]) > 0
    except Exception:
        return False
    finally:
        cur.close()
        conn.close()


def get_user_by_id(user_id: int) -> Optional[User]:
    conn, cur = _cursor()
    try:
        cur.execute(
            "SELECT id, username, email, role FROM users WHERE id = %s",
            (user_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        return User(
            id=row["id"],
            username=row["username"],
            email=row["email"],
            role=row["role"],
        )
    finally:
        cur.close()
        conn.close()


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        has_is_active = _users_has_is_active_column()
        select_is_active = ", is_active" if has_is_active else ", 1 AS is_active"
        cur.execute(
            f"SELECT id, username, email, password, role{select_is_active} FROM users WHERE email = %s",
            (email,),
        )
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        has_is_active = _users_has_is_active_column()
        select_is_active = ", is_active" if has_is_active else ", 1 AS is_active"
        cur.execute(
            f"SELECT id, username, email, password, role{select_is_active} FROM users WHERE username = %s",
            (username,),
        )
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def _create_user_unique_username(base_username: str) -> str:
    # Ensures we don't violate a UNIQUE constraint on `username` if we have one.
    conn, cur = _cursor()
    try:
        username = base_username
        suffix = 1
        while True:
            cur.execute("SELECT id FROM users WHERE username = %s", (username,))
            if not cur.fetchone():
                return username
            username = f"{base_username}{suffix}"
            suffix += 1
    finally:
        cur.close()
        conn.close()


def create_user(*, username: str, email: str, password_hash: str, role: str) -> int:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            "INSERT INTO users (username, email, password, role, created_at) "
            "VALUES (%s, %s, %s, %s, NOW())",
            (username, email, password_hash, role),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        cur.close()
        conn.close()


def update_user_password(*, user_id: int, password_hash: str) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            "UPDATE users SET password = %s WHERE id = %s",
            (password_hash, user_id),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def set_user_role(*, user_id: int, role: str) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            "UPDATE users SET role = %s WHERE id = %s",
            (role, user_id),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def list_users() -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        has_is_active = _users_has_is_active_column()
        select_is_active = ", is_active" if has_is_active else ", 1 AS is_active"
        cur.execute(
            f"SELECT id, username, email, role{select_is_active}, created_at FROM users ORDER BY created_at DESC"
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def create_waste_image(*, user_id: int, image_path: str) -> int:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            "INSERT INTO waste_images (user_id, image_path, upload_date) "
            "VALUES (%s, %s, NOW())",
            (user_id, image_path),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        cur.close()
        conn.close()


def create_classification(
    *,
    image_id: int,
    category: str,
    confidence: float,
    recommendation: str,
) -> int:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            "INSERT INTO classifications (image_id, category, confidence, recommendation, created_at) "
            "VALUES (%s, %s, %s, %s, NOW())",
            (image_id, category, confidence, recommendation),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        cur.close()
        conn.close()


def get_image_with_latest_classification(*, image_id: int, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        where_user = ""
        params: List[Any] = [image_id]
        if user_id is not None:
            where_user = "AND wi.user_id = %s"
            params.append(user_id)

        cur.execute(
            """
            SELECT
                wi.id AS image_id,
                wi.image_path,
                wi.upload_date,
                c.category,
                c.confidence,
                c.recommendation,
                c.created_at AS classification_date
            FROM waste_images wi
            LEFT JOIN classifications c
                ON c.image_id = wi.id
            LEFT JOIN (
                SELECT image_id, MAX(created_at) AS max_created_at
                FROM classifications
                GROUP BY image_id
            ) latest
                ON latest.image_id = wi.id
                AND latest.max_created_at = c.created_at
            WHERE wi.id = %s
            """ + where_user + """
            LIMIT 1
            """,
            tuple(params),
        )
        row = cur.fetchone()
        return row
    finally:
        cur.close()
        conn.close()


def get_user_history(*, user_id: int) -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT
                wi.id AS image_id,
                wi.image_path,
                c.category,
                c.confidence,
                c.recommendation,
                wi.upload_date
            FROM waste_images wi
            LEFT JOIN (
                SELECT image_id, category, confidence, recommendation, created_at
                FROM classifications
                WHERE (image_id, created_at) IN (
                    SELECT image_id, MAX(created_at)
                    FROM classifications
                    GROUP BY image_id
                )
            ) c
                ON c.image_id = wi.id
            WHERE wi.user_id = %s
            ORDER BY wi.upload_date DESC
            """,
            (user_id,),
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def admin_metrics() -> Dict[str, Any]:
    conn, cur = _cursor()
    try:
        cur.execute("SELECT COUNT(*) AS total_users FROM users")
        total_users = cur.fetchone()["total_users"]

        cur.execute("SELECT COUNT(*) AS total_uploads FROM waste_images")
        total_uploads = cur.fetchone()["total_uploads"]

        cur.execute(
            """
            SELECT category, COUNT(*) AS cnt
            FROM classifications
            GROUP BY category
            ORDER BY cnt DESC
            LIMIT 1
            """
        )
        row = cur.fetchone()
        most_common = row["category"] if row else None

        return {
            "total_users": total_users,
            "total_uploads": total_uploads,
            "most_common_waste_type": most_common,
        }
    finally:
        cur.close()
        conn.close()


def get_all_classifications() -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT
                c.id AS classification_id,
                wi.image_path,
                u.username AS user_name,
                c.category,
                c.confidence,
                c.recommendation,
                wi.upload_date,
                c.created_at AS classification_date
            FROM classifications c
            JOIN waste_images wi ON wi.id = c.image_id
            JOIN users u ON u.id = wi.user_id
            ORDER BY c.created_at DESC
            """
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def get_filtered_classifications(
    *,
    category: Optional[str] = None,
    username: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        clauses = []
        params: List[Any] = []
        if category:
            clauses.append("c.category = %s")
            params.append(category)
        if username:
            clauses.append("u.username = %s")
            params.append(username)
        if start_date:
            clauses.append("DATE(wi.upload_date) >= %s")
            params.append(start_date)
        if end_date:
            clauses.append("DATE(wi.upload_date) <= %s")
            params.append(end_date)

        where_sql = ""
        if clauses:
            where_sql = "WHERE " + " AND ".join(clauses)

        cur.execute(
            f"""
            SELECT
                c.id AS classification_id,
                wi.image_path,
                u.id AS user_id,
                u.username AS user_name,
                c.category,
                c.confidence,
                c.recommendation,
                wi.upload_date,
                c.created_at AS classification_date
            FROM classifications c
            JOIN waste_images wi ON wi.id = c.image_id
            JOIN users u ON u.id = wi.user_id
            {where_sql}
            ORDER BY c.created_at DESC
            """,
            tuple(params),
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def create_password_reset_token(*, user_id: int, token_hash: str, expires_at: dt.datetime) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            INSERT INTO password_reset_tokens (user_id, token_hash, expires_at, created_at)
            VALUES (%s, %s, %s, NOW())
            """,
            (user_id, token_hash, expires_at),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def get_valid_password_reset_token(*, token_hash: str) -> Optional[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT prt.id, prt.user_id, prt.expires_at, prt.used_at
            FROM password_reset_tokens prt
            WHERE prt.token_hash = %s
              AND prt.used_at IS NULL
              AND prt.expires_at > NOW()
            ORDER BY prt.created_at DESC
            LIMIT 1
            """,
            (token_hash,),
        )
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def mark_password_reset_token_used(*, token_hash: str) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = NOW()
            WHERE token_hash = %s
              AND used_at IS NULL
            """,
            (token_hash,),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def _dict_from_rows(rows: List[Dict[str, Any]], key_field: str, value_field: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for row in rows:
        out[str(row[key_field])] = int(row[value_field])
    return out


def get_or_create_user_stats(*, user_id: int) -> Dict[str, Any]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT user_id, points, streak, last_activity_date
            FROM user_stats
            WHERE user_id = %s
            """,
            (user_id,),
        )
        row = cur.fetchone()
        if row:
            return row
    finally:
        cur.close()
        conn.close()

    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            INSERT INTO user_stats (user_id, points, streak, last_activity_date)
            VALUES (%s, 0, 0, NULL)
            ON DUPLICATE KEY UPDATE user_id = user_id
            """,
            (user_id,),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    conn, cur = _cursor()
    try:
        cur.execute(
            "SELECT user_id, points, streak, last_activity_date FROM user_stats WHERE user_id = %s",
            (user_id,),
        )
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def update_user_stats(*, user_id: int, points_delta: int, streak: int, last_activity_date: dt.date) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            INSERT INTO user_stats (user_id, points, streak, last_activity_date)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                points = points + VALUES(points),
                streak = VALUES(streak),
                last_activity_date = VALUES(last_activity_date)
            """,
            (user_id, points_delta, streak, last_activity_date),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def get_user_challenges(*, user_id: int, on_date: dt.date) -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT
                c.id AS challenge_id,
                c.title,
                c.description,
                c.target,
                c.reward_points,
                c.challenge_type,
                c.target_category,
                c.start_date,
                c.end_date,
                COALESCE(uc.progress, 0) AS progress,
                COALESCE(uc.completed, 0) AS completed
            FROM challenges c
            LEFT JOIN user_challenges uc
                ON uc.challenge_id = c.id
               AND uc.user_id = %s
            WHERE %s BETWEEN c.start_date AND c.end_date
            ORDER BY c.id ASC
            """,
            (user_id, on_date),
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def create_challenge(
    *,
    title: str,
    description: str,
    target: int,
    reward_points: int,
    start_date: dt.date,
    end_date: dt.date,
    challenge_type: str,
    target_category: Optional[str],
) -> int:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            INSERT INTO challenges
            (title, description, target, reward_points, start_date, end_date, challenge_type, target_category)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (title, description, target, reward_points, start_date, end_date, challenge_type, target_category),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        cur.close()
        conn.close()


def get_challenges_in_range(*, start_date: dt.date, end_date: dt.date) -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT id, title
            FROM challenges
            WHERE start_date = %s AND end_date = %s
            ORDER BY id ASC
            """,
            (start_date, end_date),
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def list_challenges() -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT id, title, description, target, reward_points, challenge_type, target_category, start_date, end_date
            FROM challenges
            ORDER BY start_date DESC, id DESC
            """
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def get_challenge_by_id(*, challenge_id: int) -> Optional[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT id, title, description, target, reward_points, challenge_type, target_category, start_date, end_date
            FROM challenges
            WHERE id = %s
            """,
            (challenge_id,),
        )
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def update_challenge(
    *,
    challenge_id: int,
    title: str,
    description: str,
    target: int,
    reward_points: int,
    challenge_type: str,
    target_category: Optional[str],
    start_date: dt.date,
    end_date: dt.date,
) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            UPDATE challenges
            SET title=%s, description=%s, target=%s, reward_points=%s,
                challenge_type=%s, target_category=%s, start_date=%s, end_date=%s
            WHERE id=%s
            """,
            (
                title,
                description,
                target,
                reward_points,
                challenge_type,
                target_category,
                start_date,
                end_date,
                challenge_id,
            ),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def delete_challenge(*, challenge_id: int) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute("DELETE FROM challenges WHERE id = %s", (challenge_id,))
        conn.commit()
    finally:
        cur.close()
        conn.close()


def upsert_user_challenge_progress(*, user_id: int, challenge_id: int, progress_delta: int) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            INSERT INTO user_challenges (user_id, challenge_id, progress, completed, completed_at)
            VALUES (%s, %s, %s, 0, NULL)
            ON DUPLICATE KEY UPDATE progress = progress + VALUES(progress)
            """,
            (user_id, challenge_id, progress_delta),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def mark_user_challenge_completed(*, user_id: int, challenge_id: int) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            UPDATE user_challenges
            SET completed = 1, completed_at = NOW()
            WHERE user_id = %s
              AND challenge_id = %s
              AND completed = 0
            """,
            (user_id, challenge_id),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def get_user_overview(*, user_id: int) -> Dict[str, Any]:
    conn, cur = _cursor()
    try:
        cur.execute("SELECT COUNT(*) AS total_uploads FROM waste_images WHERE user_id = %s", (user_id,))
        total_uploads = int(cur.fetchone()["total_uploads"])

        cur.execute(
            """
            SELECT c.category, COUNT(*) AS cnt
            FROM classifications c
            JOIN waste_images wi ON wi.id = c.image_id
            WHERE wi.user_id = %s
            GROUP BY c.category
            """,
            (user_id,),
        )
        waste_distribution = _dict_from_rows(list(cur.fetchall()), "category", "cnt")

        cur.execute(
            """
            SELECT DATE(wi.upload_date) AS day, COUNT(*) AS cnt
            FROM waste_images wi
            WHERE wi.user_id = %s
              AND wi.upload_date >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)
            GROUP BY DATE(wi.upload_date)
            ORDER BY day ASC
            """,
            (user_id,),
        )
        weekly_rows = list(cur.fetchall())
        weekly_map = {str(row["day"]): int(row["cnt"]) for row in weekly_rows}

        cur.execute("SELECT COUNT(*) AS recycle_actions FROM recycle_actions WHERE user_id = %s", (user_id,))
        recycle_actions = int(cur.fetchone()["recycle_actions"])
        recycling_rate = round((recycle_actions / total_uploads) * 100, 2) if total_uploads else 0.0

        return {
            "total_uploads": total_uploads,
            "waste_distribution": waste_distribution,
            "weekly_activity": weekly_map,
            "recycling_rate": recycling_rate,
            "recycle_actions": recycle_actions,
        }
    finally:
        cur.close()
        conn.close()


def get_global_overview() -> Dict[str, Any]:
    conn, cur = _cursor()
    try:
        cur.execute("SELECT COUNT(*) AS total_uploads FROM waste_images")
        total_uploads = int(cur.fetchone()["total_uploads"])

        cur.execute(
            """
            SELECT category, COUNT(*) AS cnt
            FROM classifications
            GROUP BY category
            """
        )
        waste_distribution = _dict_from_rows(list(cur.fetchall()), "category", "cnt")

        cur.execute(
            """
            SELECT DATE(upload_date) AS day, COUNT(*) AS cnt
            FROM waste_images
            WHERE upload_date >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)
            GROUP BY DATE(upload_date)
            ORDER BY day ASC
            """
        )
        weekly_rows = list(cur.fetchall())
        weekly_map = {str(row["day"]): int(row["cnt"]) for row in weekly_rows}

        cur.execute("SELECT COUNT(*) AS recycle_actions FROM recycle_actions")
        recycle_actions = int(cur.fetchone()["recycle_actions"])
        recycling_rate = round((recycle_actions / total_uploads) * 100, 2) if total_uploads else 0.0

        return {
            "total_uploads": total_uploads,
            "waste_distribution": waste_distribution,
            "weekly_activity": weekly_map,
            "recycling_rate": recycling_rate,
            "recycle_actions": recycle_actions,
        }
    finally:
        cur.close()
        conn.close()


def create_recycle_action(*, user_id: int, category: str, points_awarded: int = 20) -> int:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            INSERT INTO recycle_actions (user_id, category, points_awarded, created_at)
            VALUES (%s, %s, %s, NOW())
            """,
            (user_id, category, points_awarded),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        cur.close()
        conn.close()


def get_learning_categories() -> List[str]:
    conn, cur = _cursor()
    try:
        cur.execute("SELECT DISTINCT category FROM learning_content ORDER BY category ASC")
        return [str(row["category"]) for row in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def get_learning_content(*, category: Optional[str] = None) -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        if category:
            cur.execute(
                """
                SELECT id, title, category, content, type
                FROM learning_content
                WHERE category = %s
                ORDER BY id ASC
                """,
                (category,),
            )
        else:
            cur.execute(
                """
                SELECT id, title, category, content, type
                FROM learning_content
                ORDER BY category ASC, id ASC
                """
            )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def get_quiz_questions(*, category: Optional[str] = None) -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        if category:
            cur.execute(
                """
                SELECT id, question, options, correct_answer, category
                FROM quiz_questions
                WHERE category = %s
                ORDER BY RAND()
                LIMIT 10
                """,
                (category,),
            )
        else:
            cur.execute(
                """
                SELECT id, question, options, correct_answer, category
                FROM quiz_questions
                ORDER BY RAND()
                LIMIT 10
                """
            )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def get_quiz_answer_map(question_ids: List[int]) -> Dict[str, str]:
    if not question_ids:
        return {}
    placeholders = ",".join(["%s"] * len(question_ids))
    conn, cur = _cursor()
    try:
        cur.execute(
            f"""
            SELECT id, correct_answer
            FROM quiz_questions
            WHERE id IN ({placeholders})
            """,
            tuple(question_ids),
        )
        rows = list(cur.fetchall())
        return {str(row["id"]): row["correct_answer"] for row in rows}
    finally:
        cur.close()
        conn.close()


def get_leaderboard(*, limit: int = 10) -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT u.username, us.points, us.streak
            FROM user_stats us
            JOIN users u ON u.id = us.user_id
            WHERE u.role = 'user'
            ORDER BY us.points DESC, us.streak DESC
            LIMIT %s
            """,
            (limit,),
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def list_users_with_stats() -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        has_is_active = _users_has_is_active_column()
        select_is_active = "u.is_active" if has_is_active else "1 AS is_active"
        cur.execute(
            """
            SELECT
                u.id,
                u.username,
                u.email,
                u.role,
                """ + select_is_active + """,
                u.created_at,
                COALESCE(us.points, 0) AS points,
                COALESCE(us.streak, 0) AS streak,
                COALESCE(uc.completed_count, 0) AS completed_challenges
            FROM users u
            LEFT JOIN user_stats us ON us.user_id = u.id
            LEFT JOIN (
                SELECT user_id, COUNT(*) AS completed_count
                FROM user_challenges
                WHERE completed = 1
                GROUP BY user_id
            ) uc ON uc.user_id = u.id
            ORDER BY u.created_at DESC
            """
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def reset_user_points(*, user_id: int) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            INSERT INTO user_stats (user_id, points, streak, last_activity_date)
            VALUES (%s, 0, 0, NULL)
            ON DUPLICATE KEY UPDATE points = 0
            """,
            (user_id,),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def set_user_active(*, user_id: int, is_active: bool) -> None:
    if not _users_has_is_active_column():
        return
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            "UPDATE users SET is_active = %s WHERE id = %s",
            (1 if is_active else 0, user_id),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def get_admin_dashboard_metrics() -> Dict[str, Any]:
    conn, cur = _cursor()
    try:
        cur.execute("SELECT COUNT(*) AS total_users FROM users")
        total_users = int(cur.fetchone()["total_users"])

        cur.execute("SELECT COUNT(*) AS total_uploads FROM waste_images")
        total_uploads = int(cur.fetchone()["total_uploads"])

        cur.execute(
            """
            SELECT category, COUNT(*) AS cnt
            FROM classifications
            GROUP BY category
            ORDER BY cnt DESC
            LIMIT 1
            """
        )
        most_common = cur.fetchone()

        cur.execute("SELECT COALESCE(SUM(points_awarded), 0) AS total_points_awarded FROM recycle_actions")
        recycle_points = int(cur.fetchone()["total_points_awarded"])
        cur.execute("SELECT COALESCE(SUM(points), 0) AS stat_points FROM user_stats")
        stat_points = int(cur.fetchone()["stat_points"])

        cur.execute(
            """
            SELECT COUNT(*) AS active_users
            FROM user_stats
            WHERE last_activity_date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)
            """
        )
        active_users = int(cur.fetchone()["active_users"])

        cur.execute(
            """
            SELECT category, COUNT(*) AS cnt
            FROM classifications
            GROUP BY category
            """
        )
        waste_rows = list(cur.fetchall())
        distribution = _dict_from_rows(waste_rows, "category", "cnt")

        cur.execute(
            """
            SELECT DATE(upload_date) AS day, COUNT(*) AS cnt
            FROM waste_images
            WHERE upload_date >= DATE_SUB(CURDATE(), INTERVAL 14 DAY)
            GROUP BY DATE(upload_date)
            ORDER BY day ASC
            """
        )
        upload_trend_rows = list(cur.fetchall())
        upload_trends = {str(row["day"]): int(row["cnt"]) for row in upload_trend_rows}

        cur.execute(
            """
            SELECT DATE(last_activity_date) AS day, COUNT(*) AS cnt
            FROM user_stats
            WHERE last_activity_date >= DATE_SUB(CURDATE(), INTERVAL 14 DAY)
            GROUP BY DATE(last_activity_date)
            ORDER BY day ASC
            """
        )
        engagement_rows = list(cur.fetchall())
        engagement_trends = {str(row["day"]): int(row["cnt"]) for row in engagement_rows}

        return {
            "total_users": total_users,
            "total_uploads": total_uploads,
            "most_common_waste_type": most_common["category"] if most_common else "N/A",
            "total_points_awarded": recycle_points + stat_points,
            "active_users_7d": active_users,
            "waste_distribution": distribution,
            "upload_trends": upload_trends,
            "engagement_trends": engagement_trends,
        }
    finally:
        cur.close()
        conn.close()


def create_learning_content(*, title: str, category: str, content: str, content_type: str) -> int:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            INSERT INTO learning_content (title, category, content, type)
            VALUES (%s, %s, %s, %s)
            """,
            (title, category, content, content_type),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        cur.close()
        conn.close()


def update_learning_content(*, content_id: int, title: str, category: str, content: str, content_type: str) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            UPDATE learning_content
            SET title=%s, category=%s, content=%s, type=%s
            WHERE id=%s
            """,
            (title, category, content, content_type, content_id),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def delete_learning_content(*, content_id: int) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute("DELETE FROM learning_content WHERE id = %s", (content_id,))
        conn.commit()
    finally:
        cur.close()
        conn.close()


def get_learning_content_by_id(*, content_id: int) -> Optional[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            "SELECT id, title, category, content, type FROM learning_content WHERE id = %s",
            (content_id,),
        )
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def list_quiz_questions_for_admin() -> List[Dict[str, Any]]:
    conn, cur = _cursor()
    try:
        cur.execute(
            """
            SELECT id, question, options, correct_answer, category
            FROM quiz_questions
            ORDER BY id DESC
            """
        )
        return list(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def create_quiz_question(*, question: str, options: str, correct_answer: str, category: str) -> int:
    token = hashlib.sha256(f"{question}-{category}-{dt.datetime.utcnow().isoformat()}".encode("utf-8")).hexdigest()[:16]
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute(
            """
            INSERT INTO quiz_questions (question, options, correct_answer, category, question_token)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (question, options, correct_answer, category, token),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        cur.close()
        conn.close()


def delete_quiz_question(*, question_id: int) -> None:
    conn, cur = _cursor(dictionary=False)
    try:
        cur.execute("DELETE FROM quiz_questions WHERE id = %s", (question_id,))
        conn.commit()
    finally:
        cur.close()
        conn.close()


def seed_learning_content() -> None:
    entries: List[Tuple[str, str, str, str]] = [
        ("Plastic Recycling Basics", "Plastic", "Rinse containers and separate by resin when possible.", "guide"),
        ("Glass Disposal Guide", "Glass", "Keep glass separate from ceramics and mirrors.", "guide"),
        ("Paper Recycling Tips", "Paper", "Avoid oily paper contamination for clean recycling streams.", "guide"),
        ("Organic Waste Composting", "Organic", "Use food scraps and yard waste for compost.", "guide"),
        ("E-waste Handling", "E-waste", "Drop batteries and electronics at approved centers.", "guide"),
    ]
    conn, cur = _cursor(dictionary=False)
    try:
        for title, category, content, content_type in entries:
            cur.execute(
                """
                INSERT INTO learning_content (title, category, content, type)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE title = title
                """,
                (title, category, content, content_type),
            )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def seed_quiz_questions() -> None:
    questions = [
        (
            "Which bin is best for clean plastic bottles?",
            '["General waste", "Recycling bin", "Organic bin", "E-waste box"]',
            "Recycling bin",
            "Plastic",
        ),
        (
            "Why should batteries never go in regular trash?",
            '["They smell", "They leak hazardous chemicals", "They are too heavy", "They are magnetic"]',
            "They leak hazardous chemicals",
            "E-waste",
        ),
        (
            "What happens to compostable organic waste?",
            '["It becomes glass", "It turns into compost", "It is burned always", "It is sorted into plastic"]',
            "It turns into compost",
            "Organic",
        ),
    ]
    conn, cur = _cursor(dictionary=False)
    try:
        for question, options, answer, category in questions:
            token = hashlib.sha256(f"{question}-{category}".encode("utf-8")).hexdigest()[:16]
            cur.execute(
                """
                INSERT INTO quiz_questions (question, options, correct_answer, category, question_token)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE question = question
                """,
                (question, options, answer, category, token),
            )
        conn.commit()
    finally:
        cur.close()
        conn.close()

