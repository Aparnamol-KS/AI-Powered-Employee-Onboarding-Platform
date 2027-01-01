# AI-Powered Employee Onboarding Platform

Employee onboarding often involves multiple documents, repetitive administrative work, and several tasks that new employees need to complete. Employees may also struggle to find relevant company information or understand what they should do next.

This project aims to simplify that process through a centralized platform where administrators can manage employees and onboarding workflows, while employees can track their progress and interact with an AI assistant.

The platform combines traditional application workflows with AI capabilities to make employee onboarding more organized, accessible, and interactive.

OnboardIQ implements these capabilities through a React frontend, FastAPI backend, PostgreSQL database, and a permission-aware AI architecture using LangGraph, Groq, Sentence Transformers, and FAISS.

## Key Features

### 1. Employee Management
- Admin dashboard for managing employee records.
- Create and manage employee profiles.
- Assign onboarding templates based on employee roles.
- Generate and manage employee invitations.
- Separate employee creation from account activation.
- View employee onboarding plans, tasks, and progress through the Admin Overview.

### 2. Onboarding Management
- Predefined onboarding templates for different roles.
- Support for Backend Developer, Frontend Developer, AI/ML Engineer, Data Analyst, and DevOps Engineer.
- Generate onboarding plans using selected templates.
- Organize onboarding activities into tasks.
- Track employee onboarding progress.
- Generate AI-assisted onboarding plan drafts for administrator review and approval.

### 3. Task Management
- View assigned onboarding tasks.
- Track task completion status.
- Support task dependencies and prerequisites.
- Prevent completion of tasks when required prerequisites are not satisfied.
- Identify the next available task.
- Allow employees to complete eligible tasks through authenticated task endpoints.

### 4. AI-Powered Knowledge Assistant (RAG)

The Knowledge Assistant helps employees find answers from company documents.

Key capabilities:
- Retrieve relevant information from ingested company documents.
- Use semantic search to identify relevant document content.
- Generate answers grounded in retrieved context.
- Handle questions when the available documents do not contain sufficient information.
- Provide document sources through structured citations.
- Use Sentence Transformers with `BAAI/bge-small-en-v1.5` for document and query embeddings.
- Use FAISS for vector similarity search.
- Filter documents based on the authenticated user's permissions before sending passages to Groq.
- Apply a relevance threshold to reduce irrelevant retrieval results.
- Return standardized refusals when evidence is insufficient or conflicting guidance is detected.
- Preserve citation identifiers and validate them against supplied passages.

### 5. AI Coworker (LangGraph Agent)

The AI Coworker is an agent-based assistant that can interact with onboarding workflows through defined tools.

Available tools include:

| Tool | Purpose |
|---|---|
| `get_my_tasks` | Retrieve the employee's tasks |
| `get_next_task` | Identify the next available task |
| `search_knowledge` | Search permitted company knowledge |

The agent interprets employee requests and selects appropriate tools.

Tools interact with existing backend services rather than directly modifying the database. Backend validation enforces employee ownership, task prerequisites, and other business rules.


### 6. Authentication and Authorization
- Role-based access for employees and administrators.
- Server-side session-based authentication.
- Secure session cookies.
- Invitation-based employee account activation.
- Access control and employee-specific data restrictions.
- Enforce active employee linkage for employee AI endpoints.


- Apply document visibility permissions before retrieval results reach the LLM.

Document visibility levels include:

| Audience | Access |
|---|---|
| Company-wide | Employees, managers, and administrators |
| Managers and admins | Managers and administrators |
| Admins only | Administrators |

The backend supports manager access rules. The manager dashboard remains a placeholder.

Unassigned managed documents are excluded from retrieval until an explicit audience is assigned.

### 7. Company Document Management

- Upload, replace, and delete company documents through the admin dashboard.
- Support PDF, DOCX, and UTF-8 TXT files.
- Set document visibility during upload or replacement.
- Replace an existing managed document by uploading a file with the same name.
- Validate upload sizes and enforce extraction limits.
- Split extracted text into chunks for semantic retrieval.
- Reuse existing embeddings for byte-identical document replacements where possible.
- Rebuild the knowledge index through the admin interface.
- Preserve document permissions when rebuilding the index.

### 8. Employee Dashboard

- Separate employee navigation into Dashboard, My Tasks, AI Coworker, and My Profile.
- Display onboarding progress and a next-task preview on the dashboard.
- Show assigned tasks, prerequisites, and completion actions in My Tasks.
- Provide a dedicated AI Coworker chat interface with citations and refusals.
- Display existing employee profile information.
- Support desktop sidebar navigation and mobile navigation.

## System Architecture

<img width="1672" height="941" alt="OnboardIQ AI onboarding platform architecture" src="https://github.com/user-attachments/assets/899d802b-64a6-4bc6-8307-af418e7470ea" />

### Presentation Layer

React and TypeScript provide the user interface for administrators and employees.

The frontend uses Vite and Tailwind CSS and includes protected routes for role-specific functionality.

Administrators can manage employees, onboarding plans, company documents, and knowledge queries. Employees can view their dashboard, manage assigned tasks, access their profile, and interact with the AI Coworker.

### Application Layer

FastAPI handles authentication, authorization, employee management, onboarding plans, and task operations.

The backend also handles:
- Employee invitation and activation workflows.
- Task ownership and prerequisite validation.
- Document upload and visibility management.
- AI request authorization and rate limiting.
- Knowledge index publication and recovery.
- AI-assisted onboarding plan draft review and approval.

SQLAlchemy manages database interactions, while Alembic manages database migrations.

### AI Layer

This layer contains two main components:

- **Knowledge Assistant:** Retrieves relevant information from company documents and generates context-grounded responses.
- **AI Coworker:** Uses LangGraph to interpret requests and invoke backend tools to retrieve onboarding information.

Both components share the authorized knowledge retrieval pipeline.

#### Knowledge Retrieval Flow

1. An administrator uploads a company document and selects its visibility.
2. The backend validates the file and extracts its text.
3. Text is split into chunks and converted into embeddings using Sentence Transformers.
4. FAISS snapshots are staged and published through a committed database generation.
5. The backend checks the authenticated user's permissions when a knowledge question is submitted.
6. The question is embedded and searched against authorized document passages.
7. Retrieved passages are checked against the configured relevance threshold.
8. Groq generates an answer using the retrieved context.
9. The backend validates citation identifiers and returns the answer with sources or a refusal.

#### AI Coworker Flow

1. An authenticated employee submits a request.
2. The backend checks employee eligibility and request limits.
3. LangGraph evaluates the request and selects an appropriate read-only tool.
4. The tool retrieves the employee's tasks, next available task, or permitted company knowledge.
5. The Coworker returns a response with the appropriate task information, citations, or refusal.

Task completion is handled separately through authenticated backend endpoints.

#### AI Security and Reliability Controls

- Read-only Coworker tools.
- Server-side role and employee ownership checks.
- Document visibility enforcement before provider calls.
- Prompt instructions that treat retrieved content as untrusted data.
- Structured citation and refusal handling.
- Retrieval relevance filtering.
- Bounded tool rounds and task payload sizes.
- Shared per-user rate limit of 10 requests per minute per backend process.

### Data Layer

PostgreSQL stores application data, while the document retrieval pipeline uses a vector store for semantic search.

PostgreSQL stores employee profiles, accounts, sessions, onboarding plans, tasks, document metadata, and the committed knowledge index generation.

FAISS stores vector representations of company document passages.

Managed document files and versioned FAISS snapshots support index publication, rebuilding, and recovery.

The index implementation includes:
- Committed generation tracking.
- Snapshot integrity checks.
- Pinned embedding model revision metadata.
- Recovery from missing or corrupt snapshots.
- Cleanup of retired managed snapshots and orphaned source files.
- Permission checks against current document records.

Task-only Coworker requests can continue when the knowledge index is unavailable.

## Technology Stack

### Frontend
- React
- TypeScript
- Vite
- Tailwind CSS
- Axios
- ESLint

### Backend
- Python
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic

### Database
- PostgreSQL
- FAISS vector store

### AI and LLM Integration
- Retrieval-Augmented Generation (RAG)
- LangGraph
- Large Language Models (LLMs)
- Groq API for LLM inference
- Sentence Transformers
- `BAAI/bge-small-en-v1.5` embeddings
- Semantic vector search
- Structured citations and evidence-based refusals

### Development and Testing
- Git and GitHub
- VS Code
- Codex
- ChatGPT
- pytest
- uv

## Application Workflow

1. An administrator logs into the platform.
2. The administrator creates an employee record.
3. An onboarding template is assigned to the employee.
4. The administrator generates an onboarding plan or reviews an AI-assisted plan draft.
5. The employee receives an invitation link.
6. The employee activates their account and logs in.
7. The employee views assigned tasks and tracks onboarding progress.
8. The employee uses the Knowledge Assistant or AI Coworker to find information in authorized company documents.
9. The AI Coworker retrieves tasks, identifies the next available task, or searches company knowledge.
10. The employee completes eligible tasks through My Tasks.
11. Backend services validate task ownership and prerequisites before persisting updates.
12. The employee dashboard and admin views reflect updated onboarding progress.

## Getting Started

### Prerequisites

- Python 3.12
- Node.js 22.12 or newer and npm
- PostgreSQL
- uv
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/Aparnamol-KS/AI-Powered-Employee-Onboarding-Platform.git
cd AI-Powered-Employee-Onboarding-Platform
```

### 2. Backend Setup

Install backend dependencies:

```bash
uv sync
```

Copy `.env.example` to `.env` at the repository root.

Start PostgreSQL and create the database and user specified in your configuration.

| Variable | Local configuration |
|---|---|
| `DATABASE_URL` | PostgreSQL connection URL using the `postgresql+psycopg://` scheme. |
| `GROQ_API_KEY` | Required for Groq-powered features. |
| `GROQ_MODEL` | Optional model override. Defaults to `openai/gpt-oss-20b`. |
| `ONBOARDIQ_ENV` | Use `development` for local setup. |
| `SESSION_COOKIE_SECURE` | Use `false` for local HTTP. |
| `TRUSTED_FRONTEND_ORIGINS` | Comma-separated frontend origins. The example includes both local Vite URLs on port 5173. |

Keep `.env` local and do not commit credentials.

Apply database migrations:

```bash
uv run alembic upgrade head
```

Create the first admin account:

```bash
uv run --env-file .env python -m backend.scripts.create_initial_admin
```

The provisioning command prompts for credentials interactively. See the [first admin guide](docs/operations/first-admin.md).

Start the backend server:

```bash
uv run uvicorn backend.app.main:app --reload
```

After applying the knowledge index generation migration, sign in as an admin and use **Company Documents → Rebuild knowledge index** to publish the first database-backed snapshot.

Task-only chat runs while the index is unavailable. All backend workers that share the database must also share the document uploads and FAISS snapshot directories.

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open the local development URL printed by Vite and sign in with the admin account.

### 4. Running Tests

From the project root:

```bash
uv run pytest
```

## Tests

From the repository root, run:

```bash
uv run pytest -q
cd frontend
npm run lint
npm run build
```

**Verified locally** — 483 backend tests passed using the project virtual environment. Frontend lint and production build passed. The backend run emitted deprecation warnings, and Vite reported a bundle-size warning.


## Build or recover the knowledge index

After migrating the database, sign in as an admin, open **Company Documents**, and choose **Rebuild knowledge index**. This publishes a database-backed FAISS snapshot from the sample documents in `data/documents` and any successfully processed uploads. Use the same action if the snapshot goes missing or becomes corrupt. Task-only Coworker requests can still run while the knowledge index is unavailable.

The upload form accepts PDF, DOCX, and UTF-8 TXT files. Uploading a file with the same name replaces the managed version. Document uploads enforce a 10 MiB file limit and bounded text extraction. Rebuilds preserve document visibility and publish a committed index generation. Backend workers sharing a database also need shared access to `data/document_uploads` and `data/vector_store`.

## Future Enhancements

Potential improvements include:

- AI-assisted onboarding template generation from job descriptions and company documents.
- Personalized onboarding plans based on employee skills and experience.
- Persistent AI conversation context.
- AI-generated onboarding assessments and quizzes.
- Automated reminders and employee communication.
- Advanced administrative analytics and reporting.
- Expanded RAG evaluation for answer correctness, citation accuracy, and refusal quality.
- Distributed rate limiting for multi-worker deployments.
- Background document processing and asynchronous index rebuilding.

## Known limitations

- The manager role has access rules, but its dashboard is a placeholder.
- Coworker conversation history lives in the open chat and is lost when leaving the page or reloading.
- The rate limit is local to each backend process.
- Live AI responses depend on Groq availability, and knowledge answers depend on the published index.
- Source IDs are validated against retrieved passages. This does not verify every claim in generated text.
- Similarity thresholds cannot reliably identify every unsupported question.
- Prompt injection can still influence response wording or routing despite server-side safeguards.
- Index rebuilds run synchronously and may re-embed the full corpus.
- Live PostgreSQL concurrency behavior requires additional validation.
- The frontend production build may report a bundle-size warning.
