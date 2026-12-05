from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.routes.ai_plan_drafts import router as ai_plan_drafts_router
from backend.app.routes.agent import router as agent_router
from backend.app.routes.company_documents import router as company_documents_router
from backend.app.routes.auth import router as auth_router
from backend.app.routes.employees import router as employees_router
from backend.app.routes.invitations import router as invitations_router
from backend.app.routes.knowledge import router as knowledge_router
from backend.app.routes.onboarding_plans import router as onboarding_plans_router
from backend.app.routes.onboarding_templates import router as onboarding_templates_router
from backend.app.routes.tasks import router as tasks_router

app = FastAPI()
app.include_router(ai_plan_drafts_router)
app.include_router(agent_router)
app.include_router(company_documents_router)
app.include_router(auth_router)
app.include_router(employees_router)
app.include_router(invitations_router)
app.include_router(knowledge_router)
app.include_router(onboarding_plans_router)
app.include_router(onboarding_templates_router)
app.include_router(tasks_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/db-health")
def database_health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1")).scalar_one()
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed.",
        ) from exc

    return {"status": "ok", "database": "connected"}
