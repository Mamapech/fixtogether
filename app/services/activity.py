def log_case(conn, case_id, status, note=None, actor_id=None):
    conn.execute(
        "INSERT INTO case_logs (case_id, status, note, actor_id) VALUES (%s, %s, %s, %s)",
        (case_id, status, note, actor_id),
    )


def notify(conn, user_id, message, case_id=None):
    if user_id:
        conn.execute(
            "INSERT INTO notifications (user_id, case_id, message) VALUES (%s, %s, %s)",
            (user_id, case_id, message),
        )


def citizen_user_of(conn, case_id):
    row = conn.execute(
        "SELECT c.user_id FROM damage_reports d JOIN citizens c ON c.citizen_id = d.citizen_id WHERE d.case_id = %s",
        (case_id,),
    ).fetchone()
    return row["user_id"] if row else None


def org_user_of(conn, org_id):
    row = conn.execute("SELECT user_id FROM organizations WHERE org_id = %s", (org_id,)).fetchone()
    return row["user_id"] if row else None
