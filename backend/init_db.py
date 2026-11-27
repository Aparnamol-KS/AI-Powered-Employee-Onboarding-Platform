from sqlalchemy.exc import OperationalError, SQLAlchemyError

from backend.app.database import Base, engine
from backend.app.models.employee import Employee  # noqa: F401 - registers its table


def main() -> None:
    if engine is None:
        print("Database initialization failed: DATABASE_URL is not configured.")
        raise SystemExit(1)

    try:
        Base.metadata.create_all(bind=engine)
    except OperationalError:
        print(
            "Database connection failed. Check that PostgreSQL is running "
            "and DATABASE_URL is configured."
        )
        raise SystemExit(1) from None
    except SQLAlchemyError:
        print("Database initialization failed due to a SQLAlchemy error.")
        raise SystemExit(1) from None

    print("Database tables initialized successfully.")


if __name__ == "__main__":
    main()
