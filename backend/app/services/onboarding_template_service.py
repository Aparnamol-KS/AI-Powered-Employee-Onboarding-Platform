import json
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.models.onboarding_template import (
    OnboardingTemplate,
    OnboardingTemplateTask,
)
from backend.app.schemas.onboarding_template import OnboardingTemplateSeed

TEMPLATE_DIRECTORY = Path(__file__).resolve().parents[3] / "data" / "templates"


class TemplateConfigurationError(Exception):
    """Raised when a built-in template definition is invalid."""


class TemplateUnavailableError(Exception):
    """Raised when a template is missing, inactive, or does not fit an employee."""


def load_template_definitions(
    directory: Path | None = None,
) -> list[OnboardingTemplateSeed]:
    template_directory = directory or TEMPLATE_DIRECTORY
    try:
        template_files = sorted(template_directory.glob("*.json"))
    except OSError as exc:
        raise TemplateConfigurationError("Could not read template definitions.") from exc

    if not template_files:
        raise TemplateConfigurationError("No onboarding template definitions were found.")

    definitions: list[OnboardingTemplateSeed] = []
    codes: set[str] = set()
    role_department_pairs: set[tuple[str, str]] = set()
    for template_file in template_files:
        try:
            definition = OnboardingTemplateSeed.model_validate(
                json.loads(template_file.read_text(encoding="utf-8"))
            )
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            raise TemplateConfigurationError(
                f"Invalid onboarding template definition: {template_file.name}."
            ) from exc

        normalized_code = definition.code.strip().casefold()
        normalized_pair = (
            definition.department.strip().casefold(),
            definition.role.strip().casefold(),
        )
        if normalized_code in codes:
            raise TemplateConfigurationError("Template codes must be unique.")
        if normalized_pair in role_department_pairs:
            raise TemplateConfigurationError(
                "Only one template may match each department and role."
            )
        codes.add(normalized_code)
        role_department_pairs.add(normalized_pair)
        definitions.append(definition)

    return definitions


def list_active_templates(db: Session) -> list[OnboardingTemplate]:
    statement = (
        select(OnboardingTemplate)
        .where(OnboardingTemplate.is_active.is_(True))
        .order_by(OnboardingTemplate.department, OnboardingTemplate.role, OnboardingTemplate.id)
    )
    return list(db.scalars(statement).all())


def get_active_template(
    db: Session,
    template_id: int,
) -> OnboardingTemplate | None:
    statement = (
        select(OnboardingTemplate)
        .options(selectinload(OnboardingTemplate.tasks))
        .where(
            OnboardingTemplate.id == template_id,
            OnboardingTemplate.is_active.is_(True),
        )
    )
    return db.scalar(statement)


def template_matches_employee(
    template: OnboardingTemplate,
    *,
    department: str,
    role: str,
) -> bool:
    return (
        template.department.strip().casefold() == department.strip().casefold()
        and template.role.strip().casefold() == role.strip().casefold()
    )


def seed_onboarding_templates(
    db: Session,
    directory: Path | None = None,
) -> int:
    """Insert missing built-in templates/tasks without replacing existing records.

    The caller owns the transaction and should commit or roll it back.
    Returns the number of template records newly created.
    """
    definitions = load_template_definitions(directory)
    created_templates = 0

    for definition in definitions:
        template = db.scalar(
            select(OnboardingTemplate).where(OnboardingTemplate.code == definition.code)
        )
        if template is None:
            template = OnboardingTemplate(
                code=definition.code,
                name=definition.name,
                department=definition.department,
                role=definition.role,
                description=definition.description,
                is_active=True,
            )
            db.add(template)
            db.flush()
            created_templates += 1

        existing_tasks = {
            task.key: task
            for task in db.scalars(
                select(OnboardingTemplateTask).where(
                    OnboardingTemplateTask.template_id == template.id
                )
            ).all()
        }
        task_ids = {key: task.id for key, task in existing_tasks.items()}
        for task_definition in definition.tasks:
            if task_definition.key in task_ids:
                continue

            prerequisite_id = (
                task_ids[task_definition.depends_on]
                if task_definition.depends_on is not None
                else None
            )
            template_task = OnboardingTemplateTask(
                template_id=template.id,
                key=task_definition.key,
                title=task_definition.title,
                description=task_definition.description,
                position=task_definition.position,
                depends_on_task_id=prerequisite_id,
            )
            db.add(template_task)
            db.flush()
            task_ids[task_definition.key] = template_task.id

    return created_templates
