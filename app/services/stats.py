from app.db import fetch_all, fetch_one


def dashboard(org_id):
    totals = fetch_one(
        """
        SELECT count(*) AS total,
               count(*) FILTER (WHERE case_status = 'pending_review') AS pending,
               count(*) FILTER (WHERE case_status IN ('case_created', 'assigned', 'in_progress', 'under_inspection', 'revision')) AS working,
               count(*) FILTER (WHERE case_status = 'closed') AS closed
        FROM damage_reports WHERE org_id = %s
        """,
        (org_id,),
    )
    money = fetch_one("SELECT COALESCE(sum(approved_budget), 0) AS budget FROM work_orders WHERE org_id = %s", (org_id,))
    rating = fetch_one(
        """
        SELECT COALESCE(avg(f.rating_score), 0) AS avg_rating, count(f.*) AS n
        FROM feedbacks f JOIN damage_reports d ON d.case_id = f.case_id WHERE d.org_id = %s
        """,
        (org_id,),
    )
    severity = fetch_all(
        """
        SELECT a.severity_level, count(*) AS n
        FROM damage_reports d
        JOIN LATERAL (SELECT * FROM ai_reports x WHERE x.case_id = d.case_id ORDER BY x.evaluated_date DESC LIMIT 1) a ON TRUE
        WHERE d.org_id = %s AND a.is_damaged
        GROUP BY a.severity_level
        """,
        (org_id,),
    )
    monthly = fetch_all(
        """
        SELECT to_char(date_trunc('month', d.report_date), 'YYYY-MM') AS month,
               count(*) AS reported,
               count(*) FILTER (WHERE d.case_status = 'closed') AS closed,
               COALESCE(sum(w.approved_budget), 0) AS budget
        FROM damage_reports d
        LEFT JOIN work_orders w ON w.case_id = d.case_id
        WHERE d.org_id = %s
        GROUP BY 1 ORDER BY 1 DESC LIMIT 12
        """,
        (org_id,),
    )
    return {
        **totals,
        "budget": float(money["budget"]),
        "avg_rating": float(rating["avg_rating"]),
        "rating_count": rating["n"],
        "severity": {row["severity_level"]: row["n"] for row in severity},
        "monthly": monthly,
    }


def technicians_of(org_id):
    return fetch_all(
        """
        SELECT t.*, (SELECT count(*) FROM work_orders w WHERE w.technician_id = t.technician_id AND w.repair_status <> 'closed') AS open_orders
        FROM technicians t WHERE t.org_id = %s ORDER BY t.technician_id
        """,
        (org_id,),
    )
