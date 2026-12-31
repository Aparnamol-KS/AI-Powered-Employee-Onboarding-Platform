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
    employee_profiles = script_directory.get_revision("0006_employee_profile_fields")
    plan_approval = script_directory.get_revision("0007_plan_approval_idempotency")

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
    assert employee_profiles is not None
    assert employee_profiles.down_revision == "0005_company_documents"
    assert plan_approval is not None
    assert plan_approval.down_revision == "0006_employee_profile_fields"
    visibility = script_directory.get_revision("0008_document_visibility")
    assert visibility is not None
    assert visibility.down_revision == "0007_plan_approval_idempotency"
    generation = script_directory.get_revision("0009_knowledge_index_generation")
    assert generation is not None
    assert generation.down_revision == "0008_document_visibility"
    assert script_directory.get_heads() == ["0009_knowledge_index_generation"]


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
        "knowledge_index_generation",
    }
