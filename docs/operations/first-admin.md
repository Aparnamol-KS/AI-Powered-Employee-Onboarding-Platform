# First administrator provisioning

OnboardIQ has no public admin-registration or setup endpoint. This command creates
the first administrator from an interactive operator terminal without putting a
password in shell history or application source code.

## Prerequisites

- Run from the repository root with the project `.venv` available through `uv`.
- Configure `DATABASE_URL` for the intended PostgreSQL database. This command
  requires PostgreSQL because it uses a transaction-level advisory lock.
- Keep `.env` local and untracked. The application reads `DATABASE_URL` from the
  process environment; `uv` can load a local env file when explicitly asked.
- Use a private interactive terminal. Do not run this command in CI or pass
  passwords as command-line arguments.

## Run from PowerShell

To have `uv` load the local `.env` for this command:

```powershell
uv run --env-file .env python -m backend.scripts.create_initial_admin
```

If the operator environment already provides `DATABASE_URL`, omit the `--env-file`
option:

```powershell
uv run python -m backend.scripts.create_initial_admin
```

The command prompts for an email, then a password and confirmation. Password
input is hidden. The email is trimmed and lowercased. Passwords must match and
contain at least 12 characters. Do not paste credentials into a command, ticket,
or log.

The command takes a PostgreSQL transaction advisory lock with the stable
64-bit key `5714577885345498161` (`0x4F4E424F41524431`). All initial-admin
provisioning processes must use this same lock. While holding it, the command
checks for any `admin` user, including inactive accounts. If one exists, the
command refuses to create another. Otherwise it creates an active admin with no
employee link and commits. The success message appears only after commit.

## Verify the account

Use an approved API client against `POST /auth/login` with a configured trusted
frontend `Origin`. Enter the email and password in the client's request editor;
do not save the request body or put the password in a shell command. A successful
login returns the session as an HttpOnly cookie, not in the response body.

## Lost or deactivated account

Initial provisioning is deliberately one-time and has no bypass. If the admin
account is lost or deactivated, follow a separate controlled operator recovery
procedure: verify authorization and database target, restore access to the
existing account through an audited maintenance operation, then verify login.
Do not rerun bootstrap or create a second admin as an undocumented workaround.
