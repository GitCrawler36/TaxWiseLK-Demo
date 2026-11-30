"""Create two synthetic accounts and two assessments for a fresh demo."""

import json
import secrets
import sqlite3

from ai import offline_explanation
from app import create_app
from database import create_user, get_db
from taxengine import calculate


def main():
    app = create_app()
    demo_password = secrets.token_urlsafe(18)
    admin_password = secrets.token_urlsafe(18)
    with app.app_context():
        db = get_db()
        try:
            with db:
                demo_id = create_user(
                    db, "demo@example.com", demo_password, "Demo Person", "000000000V", "000000000"
                )
                create_user(db, "admin@example.com", admin_password, "Demo Administrator", role="admin")
                samples = (
                    ("Salary and savings", {"employment": 2_400_000, "interest": 300_000,
                                            "apit": 30_000, "ait": 15_000}),
                    ("Salary plus freelance", {"employment": 2_400_000, "freelance": 1_000_000,
                                              "apit": 36_000}),
                )
                for label, inputs in samples:
                    result = calculate(inputs)
                    db.execute(
                        """INSERT INTO assessments (user_id, label, result, explanation)
                           VALUES (?, ?, ?, ?)""",
                        (demo_id, label, json.dumps(result), offline_explanation(result, None)),
                    )
        except sqlite3.IntegrityError:
            print("Seed accounts already exist or conflict with an existing account. No data changed.")
            return 1
    print("Demo credentials (shown once):")
    print(f"demo@example.com   {demo_password}")
    print(f"admin@example.com  {admin_password}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
