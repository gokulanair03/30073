# backend.py
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager
from datetime import date

# DB connection helper - prefer Streamlit secrets or environment variables
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "dbname": os.getenv("DB_NAME", "gp"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "Kichu@97"),
}

def build_conn_params_from_secrets(secrets: dict):
    return {
        "host": secrets.get("host", DB_CONFIG["host"]),
        "port": int(secrets.get("port", DB_CONFIG["port"])),
        "dbname": secrets.get("dbname", DB_CONFIG["dbname"]),
        "user": secrets.get("user", DB_CONFIG["user"]),
        "password": secrets.get("password", DB_CONFIG["password"]),
    }

@contextmanager
def get_conn(conn_params=None):
    params = conn_params if conn_params else DB_CONFIG
    conn = None
    try:
        conn = psycopg2.connect(**params)
        yield conn
    finally:
        if conn:
            conn.commit()
            conn.close()

# ---------- USERS CRUD ----------
def create_user(full_name: str, email: str, is_manager: bool=False, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO users (full_name, email, is_manager)
                VALUES (%s, %s, %s)
                RETURNING user_id, full_name, email, is_manager;
            """, (full_name, email, is_manager))
            return cur.fetchone()

def get_users(conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT user_id, full_name, email, is_manager FROM users ORDER BY full_name;")
            return cur.fetchall()

def get_user_by_id(user_id: int, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT user_id, full_name, email, is_manager FROM users WHERE user_id = %s;", (user_id,))
            return cur.fetchone()

# ---------- GOALS CRUD ----------
def create_goal(title: str, description: str, assigned_to: int, created_by: int, due_date: date=None, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO goals (title, description, assigned_to, created_by, due_date, status)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING *;
            """, (title, description, assigned_to, created_by, due_date, 'Draft'))
            return cur.fetchone()

def get_goal(goal_id: int, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM goals WHERE goal_id = %s;", (goal_id,))
            return cur.fetchone()

def update_goal(goal_id: int, updates: dict, conn_params=None):
    # updates: dict of column->value
    set_clause = ", ".join([f"{k} = %s" for k in updates.keys()])
    values = list(updates.values()) + [goal_id]
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"UPDATE goals SET {set_clause}, updated_at = now() WHERE goal_id = %s RETURNING *;", values)
            return cur.fetchone()

def delete_goal(goal_id: int, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM goals WHERE goal_id = %s;", (goal_id,))
            return cur.rowcount

def list_goals_for_user(user_id: int=None, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if user_id:
                cur.execute("""
                    SELECT g.*, u.full_name as assigned_to_name
                    FROM goals g
                    LEFT JOIN users u ON g.assigned_to = u.user_id
                    WHERE g.assigned_to = %s
                    ORDER BY g.due_date NULLS LAST, g.created_at DESC;
                """, (user_id,))
            else:
                cur.execute("""
                    SELECT g.*, u.full_name as assigned_to_name
                    FROM goals g
                    LEFT JOIN users u ON g.assigned_to = u.user_id
                    ORDER BY g.due_date NULLS LAST, g.created_at DESC;
                """)
            return cur.fetchall()

# ---------- TASKS CRUD ----------
def create_task(goal_id: int, created_by: int, description: str, estimated_hours: float=0, planned_date: date=None, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO tasks (goal_id, created_by, description, estimated_hours, planned_date)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING *;
            """, (goal_id, created_by, description, estimated_hours, planned_date))
            return cur.fetchone()

def get_task(task_id: int, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM tasks WHERE task_id = %s;", (task_id,))
            return cur.fetchone()

def update_task(task_id: int, updates: dict, conn_params=None):
    set_clause = ", ".join([f"{k} = %s" for k in updates.keys()])
    values = list(updates.values()) + [task_id]
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"UPDATE tasks SET {set_clause}, updated_at = now() WHERE task_id = %s RETURNING *;", values)
            return cur.fetchone()

def list_tasks_for_goal(goal_id: int, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT t.*, u.full_name as created_by_name FROM tasks t LEFT JOIN users u ON t.created_by = u.user_id WHERE t.goal_id = %s ORDER BY t.created_at DESC;", (goal_id,))
            return cur.fetchall()

def approve_task(task_id: int, approver_id: int, approve: bool=True, conn_params=None):
    # For simplicity we just flip approved and optionally set status
    updates = {"approved": approve}
    if approve:
        updates["status"] = "In Progress"
    else:
        updates["status"] = "Rejected"
    return update_task(task_id, updates, conn_params)

# ---------- FEEDBACK ----------
def create_feedback(goal_id: int=None, task_id: int=None, author_id: int=None, message: str="", is_automated: bool=False, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO feedbacks (goal_id, task_id, author_id, message, is_automated)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING *;
            """, (goal_id, task_id, author_id, message, is_automated))
            return cur.fetchone()

def list_feedbacks_for_employee(employee_id: int, conn_params=None):
    # get feedbacks for goals assigned to employee
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT f.*, g.title as goal_title, u.full_name as author_name
                FROM feedbacks f
                LEFT JOIN goals g ON f.goal_id = g.goal_id
                LEFT JOIN users u ON f.author_id = u.user_id
                WHERE g.assigned_to = %s
                ORDER BY f.created_at DESC;
            """, (employee_id,))
            return cur.fetchall()

# ---------- REPORTING ----------
def get_performance_history(employee_id: int, conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Goals and related tasks & feedbacks
            cur.execute("""
                SELECT
                    g.*,
                    COALESCE(t_count.count, 0) as task_count,
                    COALESCE(f_count.count, 0) as feedback_count
                FROM goals g
                LEFT JOIN (
                    SELECT goal_id, COUNT(*) as count FROM tasks GROUP BY goal_id
                ) t_count ON g.goal_id = t_count.goal_id
                LEFT JOIN (
                    SELECT goal_id, COUNT(*) as count FROM feedbacks GROUP BY goal_id
                ) f_count ON g.goal_id = f_count.goal_id
                WHERE g.assigned_to = %s
                ORDER BY g.created_at DESC;
            """, (employee_id,))
            goals = cur.fetchall()

            # Also fetch tasks and feedbacks separately
            cur.execute("""
                SELECT t.*, g.title as goal_title FROM tasks t
                JOIN goals g ON t.goal_id = g.goal_id
                WHERE g.assigned_to = %s
                ORDER BY t.created_at DESC;
            """, (employee_id,))
            tasks = cur.fetchall()

            cur.execute("""
                SELECT f.*, g.title as goal_title FROM feedbacks f
                LEFT JOIN goals g ON f.goal_id = g.goal_id
                WHERE g.assigned_to = %s
                ORDER BY f.created_at DESC;
            """, (employee_id,))
            feedbacks = cur.fetchall()

            return {"goals": goals, "tasks": tasks, "feedbacks": feedbacks}

# ---------- BUSINESS INSIGHTS (COUNT/SUM/AVG/MIN/MAX) ----------
def insight_goals_count_by_status(conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT status, COUNT(*) as cnt FROM goals GROUP BY status ORDER BY cnt DESC;")
            return cur.fetchall()

def insight_avg_tasks_per_goal(conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT AVG(tcount) FROM (SELECT COUNT(*) as tcount FROM tasks GROUP BY goal_id) s;")
            return cur.fetchone()[0]

def insight_tasks_sum_hours(conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT
                    SUM(estimated_hours) as total_estimated_hours,
                    SUM(spent_hours) as total_spent_hours,
                    AVG(spent_hours) as avg_spent_hours,
                    MIN(spent_hours) as min_spent_hours,
                    MAX(spent_hours) as max_spent_hours
                FROM tasks;
            """)
            return cur.fetchone()

def insight_feedback_counts(conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM feedbacks;")
            total = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM feedbacks WHERE is_automated = true;")
            auto = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM feedbacks WHERE is_automated = false;")
            manual = cur.fetchone()[0]
            return {"total": total, "automated": auto, "manual": manual}

# ---------- UTIL ----------
def run_raw_sql(sql: str, params: tuple = (), conn_params=None):
    with get_conn(conn_params) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            try:
                return cur.fetchall()
            except Exception:
                return None
