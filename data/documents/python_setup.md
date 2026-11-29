# Sample Company Python Development Setup

> Fictional sample company content for the OnboardIQ demonstration. This is not an actual company policy.

This guide explains the fictional Sample Company's local Python workflow. It covers environment preparation, dependency installation, running the backend, tests, and common setup failures. Project commands below are examples for the OnboardIQ repository; check its current `pyproject.toml`, lock file, and README if they change.

## Supported Python version

The current OnboardIQ development target is Python 3.12. Use a 64-bit Python 3.12 installation for the examples in this guide. The project specifies its Python requirement in `pyproject.toml`; that declaration is authoritative if the supported range changes. Avoid selecting another Python version just because it is installed on your machine.

On Windows, the Python launcher can help check an installation:

```powershell
py -3.12 --version
```

With `uv`, ask it which Python 3.12 interpreter it can use:

```powershell
uv python find 3.12
```

If either command cannot find Python, install a supported 3.12 build using the organization's approved software source, reopen the terminal, and repeat the check. Do not copy an executable from an unknown download or change the project requirement to hide a missing interpreter.

## Install and check `uv`

`uv` manages the project environment and reads dependency declarations from `pyproject.toml` and `uv.lock`. Install it using the approved installation instructions for your operating system. If the command is not found after installation, open a new terminal so the updated PATH is loaded. Check the executable and version with:

```powershell
uv --version
```

Use one package-management workflow for the repository. Do not mix ad-hoc `pip install` commands into the project environment; adding a dependency is a reviewed project change and should update the project declaration and lock file together.

## Create or synchronize the local environment

From the repository root, run:

```powershell
uv sync
```

`uv sync` selects a compatible interpreter, creates or updates the project-local `.venv`, and installs the dependencies described by the project lock. It may remove packages that are present in the environment but not in the lock file. It does not require installing project packages into the system Python. If the repository has a committed lock file, keep it in sync through approved dependency changes rather than editing installed packages manually.

The `uv run` command runs a program in the project environment and can create or synchronize that environment if needed. This is convenient for normal commands because it avoids requiring manual activation. If you do activate the environment, confirm the prompt or executable path indicates `.venv` before running Python tools.

## Install dependencies and configure local settings

For this repository, `uv sync` installs the declared application and development dependencies. Use `uv add package-name` for an approved runtime dependency and `uv add --dev package-name` for an approved development-only tool; review the resulting `pyproject.toml` and lock-file changes before committing.

Local configuration may be read from an ignored `.env` file. Copy placeholders from `.env.example` if present and provide credentials only through the approved secret-management process. Never paste the contents of `.env` into a pull request, terminal transcript, support ticket, or chat. If a command needs database configuration, follow the database setup guide and avoid printing environment values to diagnose it.

## Run the backend application

From the project root, start the FastAPI development server with:

```powershell
uv run uvicorn backend.app.main:app --reload
```

The import path names the Python module and the `app` object inside it. `--reload` restarts the local server when source files change; it is for development, not a production server setting. Use the documented health route to check basic startup. A database-dependent route may require local configuration, while the basic health route should not need a database connection.

To stop a foreground development server, use `Ctrl+C`. If the port is already in use, stop the other process or choose an approved alternate port; do not terminate an unknown process without checking what it is.

## Run backend tests

Run the backend suite from the repository root:

```powershell
uv run pytest -v
```

The `-v` option prints individual test names and outcomes. To focus on one test file, pass its path after `pytest`, for example `uv run pytest backend/tests/test_main.py -v`. After a focused run, run the complete suite before submitting a change so related regressions are not missed.

Report results accurately. A skipped test is not a pass; check its skip reason. Some database integration tests are skipped when database configuration is intentionally absent. Do not load `.env` merely to make a test green unless the test requires it and the database owner has approved using that local database.

## Common failures and recovery

### The Python executable cannot be found

Check `py -3.12 --version`, `uv python find 3.12`, and `uv --version`. Close and reopen the terminal if PATH has just changed. Do not delete `.venv` until its contents and the reason for the failure are understood. If the environment is corrupt, stop and ask the repository maintainer before recreating it.

### Dependency resolution or installation fails

Read the first relevant error above the final summary. Check network availability and whether `pyproject.toml` and `uv.lock` agree. Do not switch package versions or install a substitute package without review. If a lock update was interrupted, inspect `git status` and the diff before retrying.

### Imports fail

Confirm the command is run from the project root using `uv run`, then inspect the module path and package structure. For this backend, the application module is `backend.app.main`; invoking a similarly named file from another directory may use a different import path.

### A test reports a database connection error

Check whether the test is a database integration test and whether its fixture uses an isolated database. Never point tests at production. Do not expose `DATABASE_URL`; report only whether configuration is present and the sanitized error category.

### A test fails after a local edit

Run the failing test alone, read the assertion, and compare the change with the expected behavior. Do not update an expected result merely to make the test pass. Add a regression test for a corrected defect and then rerun the full suite.

### The development server cannot bind its port

Check for an existing local server. Stop only a process you recognize, or use a documented alternate port. A port-binding problem is separate from an application import or database error; diagnose one layer at a time.
