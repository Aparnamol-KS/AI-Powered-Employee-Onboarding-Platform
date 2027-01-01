# OnboardIQ

OnboardIQ is an AI-powered employee onboarding platform. New hires often have to piece together setup instructions, policies, and next steps from several documents. OnboardIQ gives employees one place to find answers and track tasks, while admins manage profiles, invitations, and onboarding plans.

## Key features

### Admins

- Create employee profiles and issue invitation links. Profile creation and account activation are separate.
- Assign role-specific templates, generate onboarding plans, and track progress. Admins can also review and approve AI-generated plan drafts.
- Upload, replace, or delete company documents, set their visibility, and rebuild the knowledge index.
- Ask the Knowledge Assistant questions about company documents and inspect its sources.

### Employees

- Activate an account through an invitation and see assigned plans, progress, and the next available task.
- Complete tasks in the task view. The backend checks ownership and prerequisites before recording completion.
- Use the AI Coworker to look up their own tasks, find their next step, or ask questions about company documents.

**Typical workflow.** An admin creates a profile, selects an onboarding template, generates a plan, and shares an invitation link. After activation, the employee follows the plan, completes tasks, and uses the Coworker when they need help finding information.

## Architecture and RAG flow

The React frontend calls FastAPI. PostgreSQL stores employee profiles, accounts, sessions, plans, tasks, and document metadata. The AI Coworker uses a single LangGraph workflow with Groq for tool selection and task responses. It shares the knowledge retrieval pipeline with the admin Knowledge Assistant.

1. An admin uploads a document. The backend extracts and chunks its text, creates embeddings with Sentence Transformers, and publishes a FAISS snapshot. Rebuilds also include the bundled sample documents.
2. For a knowledge question, the backend checks the signed-in user's role and determines which documents they can access. Employees can search company-wide documents, managers can also search management documents, and admins can search all three visibility levels, including admin-only documents.
3. The backend embeds the question and uses FAISS to retrieve relevant passages from the allowed documents. Groq generates an answer from those passages, and the API validates the citation identifiers before returning the answer and sources.

| Layer | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS, Axios |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Database | PostgreSQL |
| AI and retrieval | LangGraph, Groq, Sentence Transformers with `BAAI/bge-small-en-v1.5`, FAISS |
| Development and testing | uv, pytest, ESLint |

## AI Coworker controls

- **Read-only tools.** The Coworker can list the signed-in employee's tasks, find their next available task, and search permitted documents. The backend takes the employee ID from the authenticated session.
- **Citations and refusals.** An answered knowledge response must cite at least one supplied passage. The service rejects unknown citation IDs and signals when evidence is missing or conflicting. Knowledge answers and refusals go directly from the tool to the API. The Coworker also has an onboarding scope for unrelated requests.
- **Request and token limits.** The Coworker and Knowledge Assistant share a per-user limit of 10 requests per minute per backend process. The Coworker bounds message size, task data sent to the model, and tool rounds. Groq calls have a 1,024-token output cap and a timeout.
- **Sessions.** Invitation-based activation and server-side sessions protect employee routes. Session cookies are HttpOnly, with secure-cookie settings configurable for the environment.

## Local setup

Install Python 3.12, uv, Node.js 22.12 or newer with npm, and PostgreSQL.

```bash
git clone https://github.com/Aparnamol-KS/AI-Powered-Employee-Onboarding-Platform.git
cd AI-Powered-Employee-Onboarding-Platform
uv sync
```

Copy [`.env.example`](.env.example) to `.env` at the repository root. Start PostgreSQL and create the database and user named in your configuration. Keep your `.env` local.

| Variable | Local configuration |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection URL using the `postgresql+psycopg://` scheme. |
| `GROQ_API_KEY` | Required for Groq-powered features. |
| `GROQ_MODEL` | Optional model override. Defaults to `openai/gpt-oss-20b`. |
| `ONBOARDIQ_ENV` | Use `development` for local setup. |
| `SESSION_COOKIE_SECURE` | Use `false` for local HTTP. |
| `TRUSTED_FRONTEND_ORIGINS` | Comma-separated frontend origins. The example includes both local Vite URLs on port 5173. |

From the repository root, apply migrations, create the first admin, and start the API. The provisioning command prompts for credentials interactively. See the [first admin guide](docs/operations/first-admin.md).

```bash
uv run alembic upgrade head
uv run --env-file .env python -m backend.scripts.create_initial_admin
uv run uvicorn backend.app.main:app --reload
```

In a second terminal, start the frontend. Open the Vite URL printed in the terminal and sign in with the admin account.

```bash
cd frontend
npm ci
npm run dev
```

## Build or recover the knowledge index

After migrating the database, sign in as an admin, open **Company Documents**, and choose **Rebuild knowledge index**. This publishes the first database-backed FAISS snapshot from the sample documents in `data/documents` and any successfully processed uploads. Use the same action if the snapshot goes missing or becomes corrupt. Task-only Coworker requests can still run while the knowledge index is unavailable.

The upload form accepts PDF, DOCX, and UTF-8 TXT files. Uploading a file with the same name replaces the managed version. Backend workers sharing a database also need shared access to `data/document_uploads` and `data/vector_store`.

## Tests

From the repository root, run:

```bash
uv run pytest -q
cd frontend
npm run lint
npm run build
```

**Verified locally** — 483 backend tests passed using the project virtual environment. Frontend lint and production build passed. The backend run emitted deprecation warnings, and Vite reported a bundle-size warning.

## Known limitations

- The manager role has access rules, but its dashboard is a placeholder.
- Coworker conversation history lives in the open chat and is lost on reload.
- The rate limit is local to each backend process. Live AI responses depend on Groq availability, and knowledge answers depend on the published index.
- Source IDs are validated against retrieved passages. This does not verify every claim in generated text.

## Screenshots

| Screenshot | Placeholder |
| --- | --- |
| Admin Overview | Add a screenshot of the employee list and selected profile. |
| Employee Dashboard | Add a screenshot showing onboarding progress and the next task. |
| AI Coworker | Add a screenshot of a grounded answer with sources. |
| Company Documents | Add a screenshot showing document visibility and index controls. |
