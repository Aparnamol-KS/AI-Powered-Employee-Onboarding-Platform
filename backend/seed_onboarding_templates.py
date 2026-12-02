from backend.app.database import engine, SessionLocal
from backend.app.services.onboarding_template_service import seed_onboarding_templates


def main() -> None:
    if engine is None:
        raise SystemExit("Template seeding failed: DATABASE_URL is not configured.")

    with SessionLocal.begin() as db:
        created_count = seed_onboarding_templates(db)

    print(f"Onboarding template seed complete. New templates added: {created_count}.")


if __name__ == "__main__":
    main()
