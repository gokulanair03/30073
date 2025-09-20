# frontend.py
import streamlit as st
import backend
from datetime import datetime, date

# Use secrets if available (streamlit secrets) else env
if "db" in st.secrets:
    conn_params = backend.build_conn_params_from_secrets(st.secrets["db"])
else:
    conn_params = None  # backend will use environment vars / defaults

st.set_page_config(page_title="Performance Management System", layout="wide")

st.title("Performance Management System (PMS)")

menu = st.sidebar.selectbox("Menu", ["Dashboard", "Users", "Goals", "Tasks", "Feedback", "Reporting", "Business Insights", "Raw SQL"])

# ---------------- Dashboard ----------------
if menu == "Dashboard":
    st.header("Overview")
    users = backend.get_users(conn_params)
    st.write(f"Total users: {len(users)}")
    goals = backend.list_goals_for_user(None, conn_params)
    st.write(f"Total goals: {len(goals)}")
    tasks_count = backend.run_raw_sql("SELECT COUNT(*) as cnt FROM tasks;", conn_params=conn_params)
    if tasks_count:
        st.write(f"Total tasks: {tasks_count[0]['cnt']}")
    st.write("---")
    st.subheader("Recent goals")
    recent_goals = backend.run_raw_sql("SELECT g.*, u.full_name as assigned_to_name FROM goals g LEFT JOIN users u ON g.assigned_to = u.user_id ORDER BY g.created_at DESC LIMIT 10;", conn_params=conn_params)
    st.table(recent_goals)

# ---------------- Users ----------------
elif menu == "Users":
    st.header("Manage Users")
    with st.form("create_user_form", clear_on_submit=True):
        st.subheader("Create new user")
        name = st.text_input("Full name")
        email = st.text_input("Email")
        is_manager = st.checkbox("Is manager?")
        if st.form_submit_button("Create user"):
            if not name or not email:
                st.error("Name and email required")
            else:
                try:
                    created = backend.create_user(name, email, is_manager, conn_params)
                    st.success(f"User created: {created}")
                except Exception as e:
                    st.error(f"Error: {e}")

    st.subheader("All users")
    users = backend.get_users(conn_params)
    st.table(users)

# ---------------- Goals ----------------
elif menu == "Goals":
    st.header("Goals - Manager & Employee")
    st.info("Managers create/update goals. Employees view assigned goals and add tasks for approval.")

    # create goal
    st.subheader("Create Goal (Manager)")
    with st.form("create_goal", clear_on_submit=True):
        title = st.text_input("Title")
        desc = st.text_area("Description")
        all_users = backend.get_users(conn_params)
        options = {u["full_name"]: u["user_id"] for u in all_users}
        assigned_to_name = st.selectbox("Assign to", ["-- Select --"] + list(options.keys()))
        created_by_email = st.selectbox("Created by (manager)", ["-- Select --"] + [u["full_name"] for u in all_users if u["is_manager"]])
        due = st.date_input("Due date (optional)", value=None)
        if st.form_submit_button("Create Goal"):
            if assigned_to_name == "-- Select --" or created_by_email == "-- Select --":
                st.error("Select assigned employee and manager")
            else:
                assigned_to = options[assigned_to_name]
                created_by = next(u["user_id"] for u in all_users if u["full_name"] == created_by_email)
                created = backend.create_goal(title, desc, assigned_to, created_by, due if due else None, conn_params)
                st.success("Goal created")
                st.json(created)

    # list goals
    st.subheader("List / Update Goals")
    show_user = st.selectbox("Filter by employee", ["All"] + [u["full_name"] for u in all_users])
    if show_user != "All":
        user_id = next(u["user_id"] for u in all_users if u["full_name"] == show_user)
        goals = backend.list_goals_for_user(user_id, conn_params)
    else:
        goals = backend.list_goals_for_user(None, conn_params)
    for g in goals:
        with st.expander(f"Goal #{g['goal_id']} - {g['title']} (Status: {g['status']})"):
            st.write(g)
            # Only manager should change status - we provide a simple checkbox and require a manager id
            st.markdown("**Update (Manager only)**")
            manager = st.selectbox(f"Manager (for update) - goal {g['goal_id']}", ["-- Select --"] + [u["full_name"] for u in all_users if u["is_manager"]], key=f"mgr_{g['goal_id']}")
            new_status = st.selectbox("New status", ["Draft", "In Progress", "Completed", "Cancelled"], index=["Draft", "In Progress", "Completed", "Cancelled"].index(g['status']) if g['status'] in ["Draft","In Progress","Completed","Cancelled"] else 0, key=f"status_{g['goal_id']}")
            new_due = st.date_input("Change due date (leave as-is to keep)", value=g['due_date'] if g['due_date'] else date.today(), key=f"due_{g['goal_id']}")
            if st.button(f"Apply update to goal {g['goal_id']}", key=f"apply_{g['goal_id']}"):
                if manager == "-- Select --":
                    st.error("Manager required to update status")
                else:
                    mgr_id = next(u["user_id"] for u in all_users if u["full_name"] == manager)
                    # Simple permission check - ensure selected manager is manager
                    updates = {"status": new_status, "due_date": new_due}
                    upd = backend.update_goal(g['goal_id'], updates, conn_params)
                    st.success("Goal updated")
                    st.write(upd)

    # employees add tasks against goals
    st.subheader("Add Task (Employee)")
    with st.form("add_task_form", clear_on_submit=True):
        if len(goals) == 0:
            st.info("No goals available to add tasks.")
        else:
            goal_choices = {f"{g['goal_id']} - {g['title']}": g['goal_id'] for g in goals}
            sel = st.selectbox("Select goal", ["-- Select --"] + list(goal_choices.keys()))
            created_by = st.selectbox("Your name", ["-- Select --"] + [u["full_name"] for u in all_users])
            desc = st.text_area("Task description")
            est = st.number_input("Estimated hours", min_value=0.0, value=1.0, step=0.5)
            planned = st.date_input("Planned date", value=date.today())
            if st.form_submit_button("Create Task"):
                if sel == "-- Select --" or created_by == "-- Select --":
                    st.error("Select goal and your name")
                else:
                    goal_id = goal_choices[sel]
                    created_by_id = next(u["user_id"] for u in all_users if u["full_name"] == created_by)
                    task = backend.create_task(goal_id, created_by_id, desc, est, planned, conn_params)
                    st.success("Task created (pending manager approval)")
                    st.json(task)

# ---------------- Tasks ----------------
elif menu == "Tasks":
    st.header("Tasks - Approvals & Updates")
    all_users = backend.get_users(conn_params)
    st.subheader("Pending tasks for manager approval")
    pending = backend.run_raw_sql("SELECT t.*, g.title as goal_title, u.full_name as creator FROM tasks t JOIN goals g ON t.goal_id = g.goal_id JOIN users u ON t.created_by = u.user_id WHERE t.approved = false ORDER BY t.created_at DESC;", conn_params=conn_params)
    if pending:
        for t in pending:
            with st.expander(f"Task #{t['task_id']} for Goal: {t['goal_title']}"):
                st.write(t)
                manager = st.selectbox(f"Manager approving task {t['task_id']}", ["-- Select --"] + [u["full_name"] for u in all_users if u["is_manager"]], key=f"mgr_task_{t['task_id']}")
                if st.button("Approve", key=f"approve_{t['task_id']}"):
                    if manager == "-- Select --":
                        st.error("Select manager to approve")
                    else:
                        backend.approve_task(t['task_id'], next(u["user_id"] for u in all_users if u["full_name"] == manager), True, conn_params)
                        st.success("Task approved")
                if st.button("Reject", key=f"reject_{t['task_id']}"):
                    if manager == "-- Select --":
                        st.error("Select manager to reject")
                    else:
                        backend.approve_task(t['task_id'], next(u["user_id"] for u in all_users if u["full_name"] == manager), False, conn_params)
                        st.success("Task rejected")
    else:
        st.info("No pending tasks.")

    st.subheader("All tasks (filter)")
    status_filter = st.selectbox("Status", ["All", "Pending", "In Progress", "Completed", "Rejected"])
    q = "SELECT t.*, g.title as goal_title, u.full_name as creator FROM tasks t JOIN goals g ON t.goal_id = g.goal_id JOIN users u ON t.created_by = u.user_id"
    if status_filter != "All":
        q += " WHERE t.status = %s"
        tasks = backend.run_raw_sql(q + " ORDER BY t.created_at DESC LIMIT 200;", params=(status_filter,), conn_params=conn_params)
    else:
        tasks = backend.run_raw_sql(q + " ORDER BY t.created_at DESC LIMIT 200;", conn_params=conn_params)
    st.table(tasks)

# ---------------- Feedback ----------------
elif menu == "Feedback":
    st.header("Feedback")
    all_users = backend.get_users(conn_params)
    goals = backend.run_raw_sql("SELECT goal_id, title FROM goals ORDER BY created_at DESC LIMIT 200;", conn_params=conn_params)

    with st.form("give_feedback", clear_on_submit=True):
        st.subheader("Manager: Give Feedback")
        goal_choice = st.selectbox("Goal", ["-- Select --"] + [f"{g['goal_id']} - {g['title']}" for g in goals])
        author = st.selectbox("Author (manager)", ["-- Select --"] + [u["full_name"] for u in all_users if u["is_manager"]])
        message = st.text_area("Message")
        if st.form_submit_button("Submit Feedback"):
            if goal_choice == "-- Select --" or author == "-- Select --":
                st.error("Select goal and manager")
            else:
                goal_id = int(goal_choice.split(" - ")[0])
                author_id = next(u["user_id"] for u in all_users if u["full_name"] == author)
                f = backend.create_feedback(goal_id=goal_id, task_id=None, author_id=author_id, message=message, is_automated=False, conn_params=conn_params)
                st.success("Feedback saved")
                st.json(f)

    st.subheader("View feedback for an employee")
    emp = st.selectbox("Employee", ["-- Select --"] + [u["full_name"] for u in all_users if not u["is_manager"]])
    if emp != "-- Select --":
        emp_id = next(u["user_id"] for u in all_users if u["full_name"] == emp)
        fb = backend.list_feedbacks_for_employee(emp_id, conn_params)
        st.table(fb)

# ---------------- Reporting ----------------
elif menu == "Reporting":
    st.header("Reports - Employee Performance History")
    all_users = backend.get_users(conn_params)
    emp = st.selectbox("Select employee", ["-- Select --"] + [u["full_name"] for u in all_users if not u["is_manager"]])
    if emp != "-- Select --":
        emp_id = next(u["user_id"] for u in all_users if u["full_name"] == emp)
        report = backend.get_performance_history(emp_id, conn_params)
        st.subheader("Goals")
        st.table(report["goals"])
        st.subheader("Tasks")
        st.table(report["tasks"])
        st.subheader("Feedbacks")
        st.table(report["feedbacks"])

# ---------------- Business Insights ----------------
elif menu == "Business Insights":
    st.header("Business Insights (COUNT / SUM / AVG / MIN / MAX)")
    st.write("These are quick actionable insights administrators/managers often need.")

    st.subheader("Goals count by status (COUNT)")
    status_counts = backend.insight_goals_count_by_status(conn_params)
    st.table(status_counts)

    st.subheader("Average tasks per goal (AVG)")
    avg_tasks = backend.insight_avg_tasks_per_goal(conn_params)
    st.write(f"Average tasks per goal: {avg_tasks:.2f}" if avg_tasks is not None else "No data")

    st.subheader("Tasks hours summary (SUM, AVG, MIN, MAX)")
    hours = backend.insight_tasks_sum_hours(conn_params)
    st.write(hours)

    st.subheader("Feedback counts")
    fb_counts = backend.insight_feedback_counts(conn_params)
    st.write(fb_counts)

# ---------------- Raw SQL (for DB admin) ----------------
elif menu == "Raw SQL":
    st.header("Run raw SQL (Be careful)")
    sql = st.text_area("SQL query")
    if st.button("Run"):
        if sql.strip() == "":
            st.error("Enter SQL")
        else:
            try:
                res = backend.run_raw_sql(sql, conn_params=conn_params)
                st.write(res)
            except Exception as e:
                st.error(e)
