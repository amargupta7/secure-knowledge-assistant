import hmac
from fastapi import Header, HTTPException
from app.config import settings
from app.audit import audit

# In production, store only hashes in a managed secrets store / database. The env mapping
# is intentionally simple for this assessment
def resolve_team(api_key: str | None) -> str:
    if not api_key:
        audit("unknown", "authentication", "", "unauthorized")
        raise HTTPException(status_code=401, detail="Unauthorized")
    for candidate, team in settings.api_keys.items():
        if hmac.compare_digest(candidate, api_key):
            return team
    audit("unknown", "authentication", "", "unauthorized")
    raise HTTPException(status_code=401, detail="Unauthorized")

async def authenticated_team(x_api_key: str | None = Header(default=None)) -> str:
    return resolve_team(x_api_key)

def allowed_teams(team: str) -> list[str]:
    if team == "hr": return ["hr", "all"]
    if team == "finance": return ["finance", "all"]
    return ["all"]
