# WarmSignal Local Python Backend

Local FastAPI + Pydantic + Uvicorn implementation using in-memory repositories.

## Running Locally

From the `backend/` directory using the project virtual environment:

### Windows (PowerShell)

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe src.main:app --reload
```

Or with the virtual environment activated:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn src.main:app --reload
```

### Local Endpoints

- Health check: `GET http://127.0.0.1:8000/health`
- Swagger UI: `http://127.0.0.1:8000/docs`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`

## Local Development Authentication

Every endpoint except `GET /health` requires an `Authorization: Bearer <token>` header.
In this local phase, authentication uses a mock identity parser (`src/common/auth.py`)
designed to be replaced by Cognito/JWT validation in a later phase.

Supported Bearer tokens:

1. **Colon-delimited development token**
   - `Bearer dev:<userId>:<Group>`
   - `<Group>` must be exactly one of `Requester`, `Organisation`, or `Volunteer`.
   - Examples:
     - `Authorization: Bearer dev:req-1:Requester`
     - `Authorization: Bearer dev:org-1:Organisation`
     - `Authorization: Bearer dev:vol-1:Volunteer`
   - Optional `:expired` suffix (e.g. `dev:req-1:Requester:expired`) simulates an expired token (`401`).

2. **JSON or base64url JSON claims**
   - `{"sub": "req-1", "cognito:groups": ["Requester"]}` (optionally `"exp"`, `"displayName"`, `"region"`).

On first authenticated call, `GET /profiles/me` (and the auth dependency) bootstraps the user profile:
- `ORGANISATION`: generates an `organisationId` and sets `membershipRole = "coordinator"`.
- `VOLUNTEER`: initializes `availability = "AVAILABLE"`.
- `REQUESTER`: creates a requester profile with no organisation fields.

## Running Tests

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```
