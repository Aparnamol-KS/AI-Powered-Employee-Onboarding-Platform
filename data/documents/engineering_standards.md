# Sample Company Engineering Standards

> Fictional sample company content for the OnboardIQ demonstration. This is not an actual company policy.

This guide describes baseline engineering practices for the fictional Sample Company repositories. It complements the focused `git_workflow.md`, `code_review.md`, and `python_setup.md` guides. Repository-specific configuration and an approved design decision take precedence over a general example here.

## Readability and coding conventions

Prefer straightforward code that makes the behavior visible. Use names that describe a value's purpose, keep functions focused, and avoid adding a framework or abstraction for a one-off use. Follow the language conventions already used in the surrounding files. Python code should use clear type annotations on public functions and data structures where they improve understanding. TypeScript code should represent API data with explicit types rather than relying on unstructured values.

Keep formatting consistent with the repository's formatter or linter configuration. Run the configured checks instead of reformatting unrelated files. Comments should explain a reason or non-obvious constraint, not repeat the code line by line. When a special case is important, add a test or a short explanation near the behavior.

## Project structure

Use the existing separation of responsibilities in the repository:

- `backend/app/routes/` contains FastAPI endpoint definitions and request orchestration.
- `backend/app/schemas/` contains API input and output validation models.
- `backend/app/models/` contains SQLAlchemy database models.
- `backend/app/services/` contains reusable application operations such as document processing and retrieval.
- `backend/tests/` contains backend tests.
- `frontend/src/` contains the React and TypeScript interface.
- `data/documents/` contains sample knowledge-base source documents.
- `data/templates/` contains onboarding-plan templates.

Place a change near the responsibility it belongs to. A route should not become the home for database model definitions, and a schema should not perform database queries. Avoid creating a new layer or folder for a single trivial function unless it makes the code meaningfully clearer.

## Testing expectations

Add or update tests when behavior changes, especially for validation, persistence, error handling, dependencies, and retrieval metadata. Test normal success and the most important failure path. Use isolated temporary files or test databases. Do not point a test at production or shared development records. Mock model downloads, external APIs, and expensive services in unit tests; run real-model checks only as an explicitly requested manual smoke test.

Tests should assert observable behavior rather than private implementation details when practical. A bug fix should include a case that would have failed before the fix. There is no numeric coverage percentage set by this sample guide; useful tests for critical behavior matter more than a superficial percentage target. Run the focused tests during development and the full relevant suite before proposing integration.

## Documentation and configuration

Document new setup steps, request fields, error conditions, and operator actions where users or maintainers need them. Keep examples short and executable. Clearly label fictional sample content and avoid representing demonstration procedures as real company policy.

Read settings from the existing configuration mechanism. Do not hardcode API keys, database passwords, host-specific file paths, or model credentials. Keep `.env` local and ignored; commit only safe placeholders in example configuration. If a required setting is missing, report the setting name without printing its value.

## API development

Validate request data with the existing Pydantic schemas and return response models that match the documented contract. Use appropriate status codes for missing resources, invalid input, and conflicts. Keep route behavior small and use the existing database dependency. For a write involving multiple related rows, define a clear transaction boundary and roll back the complete operation on failure.

Use stable, human-readable errors without exposing secrets, database connection strings, stack traces, or internal file contents. Preserve existing endpoint behavior unless the task explicitly changes it. Add an API test for success and the most important error response, using dependency overrides and an isolated database.

## Database and migration safety

Keep SQLAlchemy models, schemas, and API responses consistent. Do not create or alter production tables by importing the application or running a test. Schema changes require a reviewed migration plan before execution. Use SQLAlchemy's supported query patterns and avoid loading more related data than a route needs. Test rollback and constraints in an isolated database.

## Error handling and logging

Catch errors at the layer that can respond meaningfully. Preserve exception chaining for service errors while returning a safe message to API callers. Log enough context to diagnose a failure, such as a request identifier or document path, but never log credentials, tokens, full private documents, or sensitive employee details by default.

Use the application's normal logging configuration. Do not add print statements to request handlers or silently ignore errors. For scripts, return a non-zero status and a clear explanation when setup, input validation, or persistence fails.

## Security and dependency changes

Treat user input, uploaded documents, external service responses, and serialized metadata as untrusted. Validate paths and data shapes at boundaries. Use least-privilege access. Keep secrets out of source control and report accidental exposure promptly.

Before adding a dependency, explain what it provides, check whether the existing stack already covers the need, and get approval. Prefer a small standard-library solution where it is clear and maintainable. Update the project declaration and lock file together through the established package manager; do not install packages ad hoc.

## Environment configuration and deployment expectations

Keep local development configuration separate from deploy-time configuration. Use the sample `.env.example` only to learn setting names; place real values in an approved secret store or local ignored configuration. Do not commit generated vector indexes, virtual environments, model weights, or local evaluation output.

Before deploying a change, the responsible owner should review the diff, verify required checks, confirm configuration and migrations are ready, and have a rollback or recovery approach for risky changes. This guide does not define a production deployment platform or grant deployment permission. A local successful run is not a production deployment approval.
