# WarmSignal

A winter emergency resource coordination platform connecting people in need with available resources, volunteers and organisations, powered by AWS.

This repository contains the AWS Winter Hacks 2026 MVP implementation and blueprint. The documents under `docs/` are the source of truth for Lakshya and Dinesh. No AWS resources have been deployed; do not deploy AWS resources from this README.

## What the MVP does

A requester asks for one winter item type in a region. The platform proposes an organisation inventory row that matches that region and item type and has enough unreserved quantity. Nothing is reserved until a coordinator of that organisation approves the proposal.

Approval and volunteer assignment are separate operations:

1. **Allocation** reserves the requested quantity once and marks the request `ALLOCATED`. The allocation transaction does not create a delivery.
2. **Assignment** then offers the delivery to one volunteer for 15 minutes.

If the volunteer declines or the offer expires, only that attempt ends. The reservation stays, and the system records the attempt. Another eligible volunteer can be offered the same delivery. There are at most three attempts for one delivery, including a volunteer the coordinator names when automation finds nobody eligible. After the third unsuccessful attempt the coordinator can inspect the trail and release the reservation. A coordinator cannot open a fourth attempt. Reassignment never reserves inventory again.

## Roles

| Role | Who |
|---|---|
| Requester | Creates and tracks their own requests. |
| Organisation | Owns inventory. Cognito group `Organisation`. |
| Coordinator | An organisation member with `membershipRole = coordinator`. Approves matches for that organisation only. Not a separate Cognito group and not a platform-wide role. |
| Volunteer | Accepts or declines an offer and completes the delivery. |

## Stack

React, Vite, and Tailwind on the frontend. Amazon Cognito, API Gateway HTTP API, Python 3.12 Lambda, DynamoDB, EventBridge, and SNS email. Infrastructure is AWS SAM. CI/CD is GitHub Actions with AWS OIDC. The frontend is hosted from a private S3 bucket through CloudFront. Logs go to CloudWatch.

Region: `ap-south-1` (Mumbai). Environment: one `dev` stack, `warmsignal-dev`.

The AWS account belongs to the account owner (Lakshya's brother), used with explicit permission. The owner keeps ownership of the account. Developers, CI, and agents do not use root credentials. GitHub Actions assumes a role with OIDC. There are no long-lived AWS keys in the repository.

## Repository map

| Path | Contents |
|---|---|
| `docs/architecture.md` | Runtime, roles, lifecycles, expiry, security list, cost rules |
| `docs/data-model.md` | Four DynamoDB tables, indexes, transactions, state tables |
| `docs/api.md` | HTTP routes, errors, and payloads |
| `docs/security.md` | Auth, IAM, threats, and the security test checklist |
| `docs/decisions.md` | Approved decisions and the unresolved list |
| `docs/implementation-plan.md` | Phases, file ownership, tests, and the acceptance checklist |
| `backend/` | Local FastAPI backend, services, in-memory repositories, and pytest suite |
| `frontend/` | React + Vite + Tailwind frontend MVP, API client layer, and Vitest suite |
| `infrastructure/template.yaml` | Phase 1 SAM template (HTTP API, Python 3.12 health Lambda, 4 DynamoDB tables and 11 GSIs) |
| `infrastructure/samconfig.toml` | SAM CLI defaults (`warmsignal-dev`, `ap-south-1`, no credentials) |
| `LICENSE` | Empty until the team chooses a licence. Do not name one. |

Read `docs/decisions.md` before changing a workflow. The unresolved list at the end of that file is intentional.

## How to work in this repo

- `main` receives changes only through a reviewed pull request.
- `lakshya` and `dinesh` are the two long-lived working branches.
- `frontend` is created when UI work starts, with one editor at a time.
- Lakshya owns AWS, SAM, GitHub Actions, hosting, CloudWatch, and security review.
- Dinesh owns the Python handlers, DynamoDB access, validation, matching, allocation, and assignment.
- Both review the API, the data model, integration tests, and each other's pull requests.

Commands for syncing a branch after a merge are in `docs/implementation-plan.md`.

## Account, cost, and email

Before the first deploy, set AWS Budget alerts at the amounts in the implementation plan. Alerts notify the account owner. They do not stop spending. The MVP avoids a NAT Gateway, SMS, WAF, and a custom domain. Credits must be checked before deploy, because a credit balance does not automatically cover every service.

Operational email uses one SNS topic, `WarmSignal-dev-ops`. SNS does not mail an address just because it appears on a profile. Someone must subscribe the address, and the recipient must open the AWS confirmation link. Unconfirmed subscriptions receive nothing. Confirmation links expire after three days. The topic is a shared operational inbox: every confirmed subscriber gets the same message. It is not a private message to each volunteer or requester. Offer and request state is shown in the app after sign-in.

## Local development

Phase 1 (project skeleton, local backend/frontend apps, and the SAM infrastructure baseline) has been implemented and verified locally. No AWS resources have been deployed.

### Backend (FastAPI local server)

From the repository root:

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:

- PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

- Git Bash:

```bash
source .venv/Scripts/activate
```

Install development dependencies and start the API server:

```bash
python -m pip install -r requirements-dev.txt
python -m uvicorn src.main:app --reload
```

Run backend tests from the `backend` directory:

```bash
python -m pytest
```

### Frontend (React + Vite + Tailwind)

From the repository root:

```bash
cd frontend
npm install
npm run dev
```

Run frontend tests and production build from the `frontend` directory:

```bash
npm test
npm run build
```

### Infrastructure (AWS SAM)

From the repository root (validation and local build only; do not deploy):

```bash
sam validate --lint --template-file infrastructure/template.yaml --config-file samconfig.toml
sam build --template-file infrastructure/template.yaml --config-file samconfig.toml
```

### Verified Phase 1 checks

- Backend test suite (`python -m pytest`): 23 tests passed.
- Frontend test suite (`npm test`): 26 tests passed.
- Frontend production build (`npm run build`): succeeded.
- Local FastAPI server started and `GET /health` returned `{"status":"ok"}`.
- Frontend loaded at `http://localhost:5173`.
- SAM template lint validation and local build succeeded.
- AWS deployment status: none performed.

## Licence

The licence is an open decision. `LICENSE` stays empty.
