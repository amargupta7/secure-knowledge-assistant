from fastapi import FastAPI, Depends
from pydantic import BaseModel, Field
from app.security import authenticated_team
from app.agent import ask
from app.retrieval import store
from app.audit import audit

app=FastAPI(title="Secure Knowledge Assistant",version="1.0.0",description="Team-authorized document Q&A with citations")
class AskRequest(BaseModel):
    question: str = Field(min_length=3,max_length=4000)
class AskResponse(BaseModel): answer: str; citations: list[str]; outcome: str; provider: str | None = None

@app.get("/health")
def health(): return {"status":"ok","indexed_sections":len(store.sections)}

@app.post("/ask",response_model=AskResponse)
def ask_endpoint(body: AskRequest, team: str=Depends(authenticated_team)):
    result=ask(body.question,team)
    audit(team,"POST /ask",body.question,result["outcome"])
    return result
