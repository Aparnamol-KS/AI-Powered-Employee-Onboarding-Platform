import json
from pathlib import Path

from pydantic import ValidationError

from backend.app.schemas.plan_template import PlanTemplate

TEMPLATE_DIRECTORY = Path(__file__).resolve().parents[3] / "data" / "templates"


class TemplateConfigurationError(Exception):
    """Raised when a template file is missing, malformed, or ambiguous."""


class UnsupportedRoleError(Exception):
    """Raised when no template matches an employee's role and department."""


def load_templates(directory: Path | None = None) -> list[PlanTemplate]:
    template_directory = directory or TEMPLATE_DIRECTORY
    try:
        template_files = sorted(template_directory.glob("*.json"))
    except OSError as exc:
        raise TemplateConfigurationError("Could not read template directory.") from exc

    if not template_files:
        raise TemplateConfigurationError("No onboarding templates were found.")

    templates: list[PlanTemplate] = []
    for template_file in template_files:
        try:
            template_data = json.loads(template_file.read_text(encoding="utf-8"))
            templates.append(PlanTemplate.model_validate(template_data))
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            raise TemplateConfigurationError(
                f"Invalid onboarding template: {template_file.name}."
            ) from exc

    return templates


def _normalize(value: str) -> str:
    return value.strip().casefold()


def find_template(role: str, department: str | None) -> PlanTemplate:
    role_matches = [
        template
        for template in load_templates()
        if _normalize(template.role) == _normalize(role)
    ]
    if not role_matches:
        raise UnsupportedRoleError("No onboarding template supports this role.")

    normalized_department = _normalize(department) if department else ""
    department_matches = [
        template
        for template in role_matches
        if template.department is not None
        and _normalize(template.department) == normalized_department
    ]
    generic_matches = [
        template for template in role_matches if template.department is None
    ]

    if len(department_matches) > 1 or (not department_matches and len(generic_matches) > 1):
        raise TemplateConfigurationError(
            "More than one onboarding template matches this employee."
        )
    if department_matches:
        return department_matches[0]
    if generic_matches:
        return generic_matches[0]

    raise UnsupportedRoleError(
        "No onboarding template supports this role and department."
    )
