# AI-Powered Employee Onboarding Platform

Employee onboarding often involves multiple documents, repetitive administrative work, and several tasks that new employees need to complete. Employees may also struggle to find relevant company information or understand what they should do next.

This project aims to simplify that process through a centralized platform where administrators can manage employees and onboarding workflows, while employees can track their progress and interact with an AI assistant.

The platform combines traditional application workflows with AI capabilities to make employee onboarding more organized, accessible, and interactive.



## Key Features

### 1. Employee Management
- Admin dashboard for managing employee records.
- Create and manage employee profiles.
- Assign onboarding templates based on employee roles.
- Generate and manage employee invitations.
- Separate employee creation from account activation.

### 2. Onboarding Management
- Predefined onboarding templates for different roles.
- Support for Backend Developer, Frontend Developer, AI/ML Engineer, Data Analyst, and DevOps Engineer.
- Generate onboarding plans using selected templates.
- Organize onboarding activities into tasks.
- Track employee onboarding progress.

### 3. Task Management
- View assigned onboarding tasks.
- Track task completion status.
- Support task dependencies and prerequisites.
- Prevent completion of tasks when required prerequisites are not satisfied.
- Identify the next available task.

### 4. AI-Powered Knowledge Assistant (RAG)

The Knowledge Assistant helps employees find answers from company documents.

Key capabilities:
- Retrieve relevant information from ingested company documents.
- Use semantic search to identify relevant document content.
- Generate answers grounded in retrieved context.
- Handle questions when the available documents do not contain sufficient information.
- Provide document sources where supported by the interface.

### 5. AI Coworker (LangGraph Agent)

The AI Coworker is an agent-based assistant that can interact with onboarding workflows through defined tools.

Available tools include:

| Tool | Purpose |
|---|---|
| `get_my_tasks` | Retrieve the employee's tasks |
| `get_next_task` | Identify the next available task |
| `complete_task` | Complete an eligible onboarding task |
| `search_knowledge` | Search company knowledge |

The agent interprets employee requests and selects appropriate tools.

Tools interact with existing backend services rather than directly modifying the database. Backend validation enforces employee ownership, task prerequisites, and other business rules.

### 6. Authentication and Authorization
- Role-based access for employees and administrators.
- Server-side session-based authentication.
- Secure session cookies.
- Invitation-based employee account activation.
- Access control and employee-specific data restrictions.


## System Architecture

<img width="1672" height="941" alt="architecture of ai powered employee onboarding platform" src="https://github.com/user-attachments/assets/d7777926-1950-4732-807a-04194d2801b3" />

### Presentation Layer
React and TypeScript provide the user interface for administrators and employees.

### Application Layer
FastAPI handles authentication, authorization, employee management, onboarding plans, and task operations.

### AI Layer
This layer contains two main components:

- **Knowledge Assistant:** Retrieves relevant information from company documents and generates context-grounded responses.
- **AI Coworker:** Uses LangGraph to interpret requests and invoke backend tools to interact with application workflows.

### Data Layer
PostgreSQL stores application data, while the document retrieval pipeline uses a vector store for semantic search.




## Technology Stack

### Frontend
- React
- TypeScript
- Vite
- Tailwind CSS

### Backend
- Python
- FastAPI
- SQLAlchemy
- Alembic

### Database
- PostgreSQL

### AI and LLM Integration
- Retrieval-Augmented Generation (RAG)
- LangGraph
- Large Language Models (LLMs)
- Groq API, where configured for LLM inference
- Embeddings and vector search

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
4. The employee receives an invitation link.
5. The employee activates their account and logs in.
6. The administrator generates an onboarding plan.
7. The employee views assigned tasks and tracks progress.
8. The employee uses the Knowledge Assistant to find information in company documents.
9. The employee interacts with the AI Coworker to retrieve tasks, identify next steps, and complete eligible tasks.
10. Task updates are persisted through backend services and reflected in the dashboard.



## Getting Started

### Prerequisites

- Python 3.12
- Node.js and npm
- PostgreSQL
- uv
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/Aparnamol-KS/AI-Powered-Employee-Onboarding-Platform.git
cd AI-Powered-Employee-Onboarding-Platform
```

### 2. Backend Setup

- Create and activate a Python virtual environment if one does not already exist.
- Install backend dependencies:

```bash
uv sync
```

- Configure the required environment variables using `.env.example` as a reference.
- Ensure PostgreSQL is running and the configured database exists.
- Apply database migrations:

```bash
uv run alembic upgrade head
```

- Start the backend server using the command configured for the project:

```bash
uv run uvicorn backend.app.main:app --reload
```

After applying the knowledge index generation migration, sign in as an admin and use
**Company Documents → Rebuild knowledge index** to publish the first database-backed
snapshot. You can use the same action to recover a missing or corrupt index. Task-only
chat runs while the index is unavailable. All backend workers that share the database
must also share the document uploads and FAISS snapshot directories.

*Adjust the import path if your FastAPI application uses a different package layout.*

### 3. Frontend Setup

- Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

- Open the local development URL printed by Vite.

### 4. Running Tests

- From the project root:

```bash
uv run pytest
```

## Future Enhancements

Potential improvements include:

- AI-assisted onboarding template generation from job descriptions and company documents.
- Personalized onboarding plans based on employee skills and experience.
- Intelligent progress monitoring and identification of onboarding blockers.
- Persistent AI conversation context.
- AI-generated onboarding assessments and quizzes.
- Automated reminders and employee communication.
- Advanced administrative analytics and reporting.
