from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

from backend.app import models  # noqa: F401 - registers all model tables
from backend.app.database import Base

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_alembic_uses_project_migration_directory() -> None:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    script_directory = ScriptDirectory.from_config(config)

    assert Path(script_directory.dir).resolve() == (
        PROJECT_ROOT / "backend" / "alembic"
    ).resolve()


def test_migration_chain_includes_document_and_plan_assignment_changes() -> None:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    script_directory = ScriptDirectory.from_config(config)
    baseline = script_directory.get_revision("0001_existing_schema")
    authentication = script_directory.get_revision("0002_authentication_tables")
    templates = script_directory.get_revision("0003_onboarding_templates")
    plan_assignments = script_directory.get_revision("0004_plan_template_assignments")
    company_documents = script_directory.get_revision("0005_company_documents")

    assert baseline is not None
    assert baseline.down_revision is None
    assert authentication is not None
    assert authentication.down_revision == "0001_existing_schema"
    assert templates is not None
    assert templates.down_revision == "0002_authentication_tables"
    assert plan_assignments is not None
    assert plan_assignments.down_revision == "0003_onboarding_templates"
    assert company_documents is not None
    assert company_documents.down_revision == "0004_plan_template_assignments"
    assert script_directory.get_heads() == ["0005_company_documents"]


def test_all_existing_models_are_registered_in_metadata() -> None:
    assert set(Base.metadata.tables) == {
        "employees",
        "onboarding_plans",
        "tasks",
        "users",
        "sessions",
        "invitations",
        "manager_assignments",
        "onboarding_templates",
        "onboarding_template_tasks",
        "company_documents",
    }
