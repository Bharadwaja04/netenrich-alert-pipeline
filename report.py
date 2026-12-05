"""After-run summary, using pandas."""
import pandas as pd

import config


def show(db, sent_count):
    stored = db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    rejected = pd.read_sql("SELECT reason FROM rejected", db)
    print(f"stored: {stored}, rejected: {len(rejected)}, "
          f"lost: {sent_count - stored - len(rejected)}")
    print(rejected["reason"].value_counts().to_string())

    n = pd.read_sql("SELECT customer_id, rank, servers, created, sent FROM notifications", db)
    print(f"notifications: {len(n)}, still unsent: {n['sent'].isna().sum()}")
    print(f"problems covered by these notifications: {n['servers'].sum()}")
    n["severity"] = n["rank"].map(dict(enumerate(config.SEVERITIES)))
    n["customer"] = n["customer_id"].eq("cust-000").map({True: "noisy", False: "others"})
    n["delay_s"] = n["sent"] - n["created"]
    table = n.groupby(["severity", "customer"])["delay_s"].agg(["count", "median", "max"])
    print(table.round(1).to_string())

    late = n[(n["severity"] == "critical") & (n["delay_s"] > config.CRITICAL_DEADLINE_SECONDS)]
    print(f"critical notifications later than {config.CRITICAL_DEADLINE_SECONDS}s: {len(late)}")
