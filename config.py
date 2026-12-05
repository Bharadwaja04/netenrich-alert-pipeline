"""All constants live here."""

REQUIRED_FIELDS = ["alert_id", "customer_id", "source", "check", "severity"]
SEVERITIES = ["critical", "warning", "info"]  # most urgent first

# Simulation of the burst in the problem statement
TOTAL_ALERTS = 200_000
BURST_SECONDS = 300
BATCH_SIZE = 500
CUSTOMERS = 500
SENDS_PER_SECOND = 10  # assumption: how fast the notifier can send
CRITICAL_DEADLINE_SECONDS = 30
GROUP_WAIT_SECONDS = 30  # non-critical notifications wait this long to be grouped
