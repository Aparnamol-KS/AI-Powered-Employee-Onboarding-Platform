"""Compatibility imports for reading the JSON definitions used to seed templates.

Plan generation itself reads the employee's explicitly selected database template.
"""

from pathlib import Path

from backend.app.services.onboarding_template_service import (
    TemplateConfigurationError,
    load_template_definitions,
)
from backend.app.schemas.onboarding_template import OnboardingTemplateSeed


def load_templates(directory: Path | None = None) -> list[OnboardingTemplateSeed]:
    return load_template_definitions(directory)
