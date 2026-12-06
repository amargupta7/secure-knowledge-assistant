import json, logging
from datetime import datetime, timezone
from app.config import settings
log = logging.getLogger("ska.audit")

def audit(team: str, tool: str, query: str, outcome: str) -> None:
    # Query text is logged per assessment requirements. Never pass credentials or
    # retrieved document text to this function.
    event = {"timestamp": datetime.now(timezone.utc), "team": team,
             "tool": tool, "query": query[:2000], "outcome": outcome}
    try:
        import psycopg
        with psycopg.connect(settings.database_url, connect_timeout=2) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS audit_events (
                id BIGSERIAL PRIMARY KEY, occurred_at TIMESTAMPTZ NOT NULL,
                team TEXT NOT NULL, tool TEXT NOT NULL, query_text TEXT NOT NULL,
                outcome TEXT NOT NULL)""")
            conn.execute("INSERT INTO audit_events (occurred_at,team,tool,query_text,outcome) VALUES (%s,%s,%s,%s,%s)",
                         (event["timestamp"], team, tool, event["query"], outcome))
    except Exception as exc:
        # stdout logging is a resilient fallback, not silent loss.
        log.warning("Audit DB unavailable; emitting sanitized event to service log: %s", type(exc).__name__)
        event["timestamp"] = event["timestamp"].isoformat()
        log.info("AUDIT %s", json.dumps(event, ensure_ascii=False))
