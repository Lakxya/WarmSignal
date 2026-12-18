# WarmSignal — Implementation Plan and Team Tasks

**Team:** Lakshya and Dinesh  
**Repository:** `Lakxya/WarmSignal`  
**Target:** AWS Winter Hacks 2026 MVP  
**Region:** `ap-south-1`

## 1. Team ownership

### Lakshya — Cloud platform, DevSecOps and integration

Primary ownership:
- AWS account preparation and cost controls.
- IAM and Cognito infrastructure.
- AWS SAM infrastructure.
- API Gateway and Lambda infrastructure integration.
- GitHub Actions CI/CD.
- Security configuration and deployment.
- CloudWatch and operational monitoring.
- Frontend integration and final deployment.
- Architecture and security documentation.

### Dinesh — Backend and product engineering

Primary ownership:
- Python backend structure.
- Request and inventory APIs.
- DynamoDB access layer.
- Matching and allocation logic.
- Delivery assignment and expiry/reassignment logic.
- Input validation and error handling.
- Backend unit and integration tests.
- API documentation and sample payloads.

### Joint ownership

Both developers must:
- Agree on the data model and API contract before implementing dependent features.
- Review each other's pull requests.
- Test the complete request-to-delivery lifecycle.
- Review security-sensitive changes.
- Prepare README, architecture diagram, demo data, and demo video.

## 1.1 File boundaries

| Path | Owner |
|---|---|
| `infrastructure/`, `.github/workflows/` | Lakshya |
| `backend/` | Dinesh |
| `frontend/` | Lakshya, on the `frontend` branch, one editor at a time |
| `docs/architecture.md`, `docs/data-model.md`, `docs/decisions.md`, this plan | Joint review |
| `docs/api.md` | Dinesh drafts changes, both approve |
| `docs/security.md` | Lakshya |
| `README.md` | Joint |

Backend layout to create in Phase 1:

```text
backend/src/handlers/health.py
backend/src/handlers/profiles.py
backend/src/handlers/requests.py
backend/src/handlers/inventory.py
backend/src/handlers/allocations.py
backend/src/handlers/deliveries.py
backend/src/handlers/assignments.py
backend/src/services/matching.py
backend/src/services/allocation.py
backend/src/services/assignment.py
backend/src/services/expiry.py
backend/src/services/notifications.py
backend/src/services/transitions.py
backend/src/repositories/profiles_repo.py
backend/src/repositories/requests_repo.py
backend/src/repositories/inventory_repo.py
backend/src/repositories/deliveries_repo.py
backend/src/repositories/transactions.py
backend/src/common/auth.py
backend/src/common/errors.py
backend/src/common/validation.py
backend/src/common/time.py
backend/src/common/responses.py
backend/src/common/logging.py
backend/tests/
backend/requirements.txt
backend/requirements-dev.txt
```

Handlers stay thin. Conditions live in `services/` and `repositories/transactions.py`. Tests should not need a live AWS account. Use a fake repository that enforces conditional writes. Use moto only where it already supports the single-table call under test. Do not add LocalStack.

The Lambda runtime supplies `boto3`. Declared dependencies stay small: `pytest` for development. No web framework and no Amplify.

## 2. Phase 0 — Repository and collaboration

**Objective:** Freeze the blueprint on `main` and align branches before application code.

**Owner:** Both. Lakshya opens the documentation pull request from `lakshya`. Dinesh reviews it.

**Current Git facts:** Checked-out branch is `lakshya`, tracking `origin/lakshya`. Commit `8f2ed13` (`docs: finalise WarmSignal architecture blueprint`) is on that branch and contains the six documents under `docs/`. `README.md` in that commit was still the original two-line stub. Later documentation edits on the working tree, including the README, still need a team commit. Do not treat an agent session as that commit. `main` and `origin/dinesh` are at `be6c546` and do not contain the blueprint. `origin/dinesh` has no unique commits. There is no `frontend` branch.

**Tasks:**
- [ ] Review `README.md`, `docs/architecture.md`, `docs/data-model.md`, `docs/api.md`, `docs/security.md`, `docs/decisions.md`, and this plan.
- [ ] Sign the checklist in section 14.
- [ ] Open a pull request from `lakshya` into `main`. Review it. Merge it through GitHub. No direct push to `main`, and no agent merge.
- [ ] Update `dinesh` from the new `main` (commands in section 12). `origin/dinesh` has no unique commits, so a merge is enough. Do not recreate the branch.
- [ ] Confirm `lakshya` and `dinesh` track their remotes.
- [ ] Agree the file boundaries in section 1.1.

**Files:** documentation only. Application code and `infrastructure/template.yaml` stay empty in this phase.

**Dependencies:** none.

**Tests:** the two reviewers check the consistency list in section 15 by reading the docs. No automated test exists yet.

**Definition of done:** `main` contains the blueprint, both long-lived branches contain that commit, and both names are on the sign-off list.

**Acceptance criteria:** Both developers can commit and push to their own branches and open pull requests into `main`.

## 3. Phase 1 — Project skeleton and local development

**Objective:** A valid SAM app, a backend package, and a frontend shell that run on a laptop.

**Owner:** Dinesh for backend; Lakshya for frontend and the SAM skeleton.

**Dependencies:** Phase 0 merged to `main`.

**Tasks:**
- [x] Create the Python virtual environment and `backend/requirements.txt` plus `backend/requirements-dev.txt`.
- [x] Create the modules in section 1.1. The health endpoint returns `{ "status": "ok" }`. Other handler modules provide the route structure for their respective implementation phases.
- [x] Add Pytest and `backend/tests/test_health.py`.
- [x] Create the Vite React application with Tailwind and routing.
- [x] Build shared navigation and a role-aware dashboard shell using fixture roles.
- [x] Replace the empty `infrastructure/template.yaml` with a SAM app that defines the HTTP API, the health function, and the four on-demand tables with the indexes in `data-model.md`. `sam validate` must pass.
- [x] Add `infrastructure/samconfig.toml` with stack name `warmsignal-dev` and region `ap-south-1`. No credentials in that file.
- [x] Extend `.gitignore` for `node_modules/`, `dist/`, `.aws-sam/`, and frontend env files. `.env` and Python caches are already ignored.
- [x] Add the concrete local commands to `README.md` once they are true.

**Files:** the tree in section 1.1, `frontend/**`, `infrastructure/template.yaml`, `infrastructure/samconfig.toml`, `.gitignore`, `README.md`.

**Tests:** `pytest` runs the health test. `sam validate` succeeds. `npm run build` succeeds.

**Definition of done:** a new teammate can install dependencies, run the health test, build the frontend, and validate the template without AWS credentials.

**Acceptance criteria:** Frontend and backend run locally; SAM template validates.

## 4. Phase 2 — Authentication and profiles

**Objective:** A signed-in user gets a profile whose role matches their Cognito group, and the API rejects missing or mismatched tokens.

**Owner:** Lakshya for Cognito, the JWT authorizer, and CORS on the API. Dinesh for the profile handler and authorisation helper.

**Dependencies:** Phase 1 template. Hosted UI can be tested before the React auth code in Phase 7.

**Tasks:**
- [x] Create the user pool and a public app client with no secret. Enable email verification. Set the Hosted UI callback to `http://localhost:5173/auth/callback` for dev.
- [x] Configure groups `Requester`, `Organisation`, and `Volunteer` only.
- [x] Configure the HTTP API JWT authorizer for the ID token (`aud` = app client id, issuer in `ap-south-1`). Leave `GET /health` without an authorizer.
- [x] Implement `GET /profiles/me` and `PUT /profiles/me` as in `api.md`.
- [x] On first load, create the profile from the token (`userId` from `sub`, `role` from the single valid group, `displayName` from trimmed Cognito `name` when 1–80 characters or otherwise trimmed email prefix before `@` when 1–80 characters—returning `400 VALIDATION_ERROR` without creating the profile or truncating if neither is valid—and `region` initially unset). An organisation profile generates `organisationId` and sets `membershipRole = coordinator`; requester and volunteer profiles omit organisation fields; volunteers start `availability = AVAILABLE` with `volunteerPk` and `volunteerSk` omitted until `PUT /profiles/me` saves a valid `region` (never writing `None`, `null`, or placeholder index keys).
- [x] Enforce server-side that the caller's profile has a valid `region` set via `PUT /profiles/me` before `POST /requests`, `POST /inventory`, or `POST /deliveries/{deliveryId}/accept` is allowed, returning `400 VALIDATION_ERROR` (`"Set your region in your profile before performing this action."`) when unset.
- [x] Reject tokens whose group does not match `profile.role`, and reject tokens with more than one of the three groups.
- [x] Ignore `role`, `organisationId`, and `membershipRole` in the body.
- [ ] Add Lambda adapter and authenticated profile Lambda/SAM integration (`infrastructure/template.yaml`).
- [ ] Wire `DynamoDBProfilesRepository` into runtime container/handlers for the profile API.
- [ ] Verify real Cognito sign-in and deployed API integration testing (three group test users plus tampered role denial).

**Files:** `infrastructure/template.yaml`, `backend/src/handlers/profiles.py`, `backend/src/common/auth.py`, `backend/src/repositories/profiles_repo.py`, `backend/tests/test_authz.py`.

**Tests:** missing token is 401; wrong group for the route is 403; body cannot change `membershipRole`; bootstrap resolves `displayName` from valid `name` or email-prefix fallback (1–80 chars), rejects invalid candidates with `400 VALIDATION_ERROR` without creating a profile or truncating, and leaves `region` unset; volunteer `volunteerPk`/`volunteerSk` stay omitted while `region` is unset and populate per `data-model.md` when `PUT /profiles/me` sets `region`; organisation bootstrap sets `coordinator`; volunteer and requester profiles have no `organisationId`; missing profile `region` rejects `POST /requests`, `POST /inventory`, and `POST /deliveries/{deliveryId}/accept` with `400 VALIDATION_ERROR`.

**Definition of done:** three test users, one per group, can obtain an ID token and read their own profile. A fourth call with a tampered role claim is denied.

**Acceptance criteria:** Each test user can sign in, the API identifies their role and bootstraps their profile with `region` initially unset, and region-gated actions remain blocked server-side until `region` is set through `PUT /profiles/me`.

## 5. Phase 3 — Requests and inventory

**Objective:** Requesters create immutable requests, the matcher stores a proposal without reserving stock, and organisations manage only their own inventory.

**Owner:** Dinesh. Lakshya reviews the IAM actions added for the new handlers.

**Dependencies:** Phase 2 profiles. Matching needs the inventory indexes from Phase 1.

**Tasks:**
- [ ] Implement request and inventory repositories, including the GSIs in `data-model.md`.
- [ ] Implement create, get, list-mine, and cancel for requests. Cancel succeeds only for `OPEN`.
- [ ] Persist the proposal on create. Implement dismiss and rematch.
- [ ] Implement inventory create, list-by-organisation, get, and `availableQtyDelta` update.
- [ ] Enforce organisation ownership from the profile, not the body.
- [ ] Validate the enums, quantity range, and region pattern from `api.md`.
- [ ] Paginate list endpoints with `nextToken`.
- [ ] Add tests for invalid quantities, unsupported item types, cross-organisation reads, and a retry of the same `Idempotency-Key`.

**Files:** `backend/src/handlers/requests.py`, `backend/src/handlers/inventory.py`, `backend/src/services/matching.py`, `backend/src/common/validation.py`, the request and inventory repositories, `backend/tests/test_matching.py`, `backend/tests/test_validation.py`.

**Tests:** proposal does not change `availableQty` or `reservedQty`; dismiss excludes that inventory id; a second organisation cannot read the first organisation's inventory; quantity above 100 is rejected; duplicate create key returns the original `requestId`.

**Definition of done:** the exit criteria hold against the fake repository, and `docs/api.md` examples still match the handler responses.

**Acceptance criteria:** A requester can create a request and an organisation can manage its own inventory.

## 6. Phase 4 — Matching and atomic allocation

**Objective:** Coordinator approval reserves stock exactly once and writes no delivery row.

**Owner:** Dinesh. Lakshya reviews the transaction and the allocation function's IAM policy.

**Dependencies:** Phase 3 proposals and inventory quantities.

**Tasks:**
- [ ] Keep candidate selection in the matcher from Phase 3. Approval reads the stored proposal and does not accept an inventory id from the client.
- [ ] Require `membershipRole = coordinator` and the same `organisationId` as the proposal.
- [ ] Implement the allocation `TransactWriteItems` from `data-model.md` section 6.A.
- [ ] Store `allocationIdempotencyKey`. Same key returns the current allocation. A different key after success returns 409.
- [ ] Leave assignment for Phase 5. This phase must not put a row in `Deliveries`.
- [ ] Test two concurrent approvals, insufficient stock, a mismatched region or item, and a coordinator from another organisation.

**Files:** `backend/src/handlers/allocations.py`, `backend/src/services/allocation.py`, `backend/src/repositories/transactions.py`, `backend/tests/test_allocation.py`, IAM in `infrastructure/template.yaml`.

**Tests:** one approval changes quantities once; the losing concurrent approval leaves quantities unchanged; a failed transaction writes neither the request nor the inventory row; no delivery item exists afterward; `availableQty` cannot go negative.

**Definition of done:** the exit criteria are covered by `test_allocation.py`, and a cross-organisation approve returns 404.

**Acceptance criteria:** A request can be approved once, and inventory is reserved exactly once.

## 7. Phase 5 — Volunteer assignment and reassignment

**Objective:** Offers, acceptance, expiry, and reassignment stay race-safe, and the third failure stops.

**Owner:** Dinesh for the assignment service, accept/decline, and the worker handler. Lakshya for the EventBridge rule, reserved concurrency, and the worker's IAM role.

**Dependencies:** Phase 4 reservation. The worker also repairs `ASSIGNING` rows that have no delivery yet.

**Tasks:**
- [ ] Implement volunteer locks and `activeDeliveryId` as specified in `data-model.md` section 6.B–D.
- [ ] Select volunteers by region, exclude `attemptedVolunteerIds`, and skip anyone who is not `AVAILABLE`.
- [ ] Create each attempt with server-generated `expiresAt` of 15 minutes.
- [ ] Implement accept and decline. Accept requires `expiresAt > now`.
- [ ] Add the EventBridge `rate(1 minute)` rule, timeout 60 seconds, reserved concurrency 1.
- [ ] After the allocation transaction commits, call the assignment transaction from the allocation handler. Keep the delivery out of the allocation transaction. If assignment fails, leave the reservation and an empty `activeDeliveryId`. An idempotent replay of the allocation key returns the stored request and any existing delivery, and does not create another attempt.
- [ ] Implement the worker flow in `architecture.md`: expire conditionally, release the volunteer, reassign or set `ATTEMPT_LIMIT`, then scan `RequestsByDispatch`. A retry that finds the offer already expired resumes through that scan when no replacement exists, and does nothing when a pending replacement is already the active delivery.
- [ ] Allow a coordinator to name a volunteer only when `assignmentBlockReason = NO_ELIGIBLE_VOLUNTEER` and `attemptCount < 3`.
- [ ] Reject a fourth attempt.
- [ ] Keep inventory updates out of these functions.

**Files:** `backend/src/handlers/allocations.py`, `backend/src/handlers/assignments.py`, `backend/src/handlers/deliveries.py`, `backend/src/services/assignment.py`, `backend/src/services/expiry.py`, `backend/tests/test_assignment.py`, `backend/tests/test_expiry.py`, EventBridge resources in `infrastructure/template.yaml`.

**Tests:** reassignment leaves both inventory quantities unchanged; two workers produce one new active delivery; accept at `expiresAt` fails; accept versus expire yields one winner; attempt 4 is not created; a coordinator from another organisation cannot assign; a retried expire does not create a second replacement when one already exists, and recovery creates exactly one replacement when the expire write committed and no replacement exists.

**Definition of done:** `test_assignment.py` and `test_expiry.py` pass locally, and the template contains the schedule.

**Acceptance criteria:** An expired offer can be reassigned safely without duplicate stock reservation or duplicate active assignments.

## 8. Phase 6 — Delivery completion and notifications

**Objective:** Completion finalises stock, and email follows committed state.

**Owner:** Dinesh for completion, coordinator release, and the notification helper. Lakshya for the SNS topic, topic policy, and subscription runbook.

**Dependencies:** Phase 5 attempt states. SNS confirmation is a human step and can start as soon as the topic exists.

**Tasks:**
- [ ] Implement completion from `data-model.md` section 6.E, including `IN_TRANSIT` as an optional preceding transition.
- [ ] Release the volunteer lock and decrease `reservedQty` by `allocatedQuantity` once.
- [ ] Set the request to `FULFILLED` and dispatch `COMPLETED`.
- [ ] Implement coordinator release for an `ALLOCATED` request whose active delivery is absent, `PENDING_ACCEPTANCE`, `EXPIRED`, or `DECLINED`. Do not release after `ACCEPTED`, `IN_TRANSIT`, or `DELIVERED`. Release returns reserved stock once and does not create an attempt.
- [ ] Create the SNS topic `WarmSignal-dev-ops`. Restrict `sns:Publish` to the notification role.
- [ ] Subscribe the team's operational inboxes and complete the AWS confirmation links.
- [ ] Publish only after `lastNotifiedEventKey` is stored, for allocation reserved, coordinator intervention, and delivery completed.
- [ ] Test a notification failure after the state commit and show that quantities stay correct.

**Files:** `backend/src/services/notifications.py`, completion and release paths in `backend/src/handlers/deliveries.py` and `backend/src/handlers/allocations.py`, `backend/tests/test_completion.py`, `backend/tests/test_notifications.py`, SNS resources in `infrastructure/template.yaml`.

**Tests:** a second deliver call does not change `reservedQty` again; release returns stock to `availableQty`; reassignment tests from Phase 5 still show no inventory write; publish is skipped when `lastNotifiedEventKey` already matches.

**Definition of done:** the completion and release tests pass, and a confirmed inbox receives one message for a completed demo delivery.

**Acceptance criteria:** A volunteer can complete a delivery and the system records the final state correctly.

## 9. Phase 7 — Frontend and integration

**Objective:** Each role finishes its workflow in the browser against the dev API.

**Owner:** Lakshya on the `frontend` branch. Dinesh supports contract mismatches and fixes handlers on `dinesh`.

**Dependencies:** Phases 2 through 6 deployed or available through `sam local`. Create `frontend` from `main` when this phase starts. One person edits `frontend/**` at a time.

**Tasks:**
- [ ] Cognito Hosted UI with authorization code and PKCE. Store tokens in `sessionStorage`.
- [ ] Requester dashboard: create request, list mine, cancel while `OPEN`.
- [ ] Organisation inventory dashboard.
- [ ] Coordinator proposal queue, approve, dismiss, intervention list, manual assign, release.
- [ ] Volunteer list, accept, decline, deliver. The in-transit control can wait.
- [ ] Loading, empty, and error states using the API error codes.
- [ ] Role-specific navigation.
- [ ] Fictional data only. No real personal addresses or phone numbers.
- [ ] Vitest smoke tests that each role's navigation omits the other roles' actions.

**Files:** `frontend/src/**`, `frontend/package.json`, `backend` fixes only when a response disagrees with `docs/api.md`.

**Tests:** `npm test` covers the three navigation smoke tests. A manual pass performs one create, one approve, one accept, and one deliver.

**Definition of done:** the exit criteria are true on localhost against the API, and the smoke tests pass.

**Acceptance criteria:** All three user roles can complete their intended workflows through the UI.

## 10. Phase 8 — CI/CD, security and deployment

**Objective:** Reviewed pulls are tested automatically, and deploy uses short-lived AWS credentials in `ap-south-1`.

**Owner:** Lakshya. Dinesh reviews the IAM policies and the security checklist.

**Dependencies:** Phases 1 through 7. Complete the billing checklist below before the first `sam deploy` or deploy workflow run.

**Pre-deployment billing checklist:**
- [ ] The account owner has confirmed this deploy is allowed.
- [ ] The console region is `ap-south-1`.
- [ ] Billing shows which credits exist, when they expire, and which services they exclude. Do not treat credits as cover for every service.
- [ ] A budget alert exists at 10 USD and another at 25 USD, emailed to the account owner. These alerts do not stop spending.
- [ ] The template has no NAT Gateway, no WAF, no custom domain, and no SMS.
- [ ] After deploy, Cost Explorer is checked once.
- [ ] The team has a dated note to delete `warmsignal-dev` after the event.

**Tasks:**
- [ ] Add `.github/workflows/ci.yml`. On pull requests run `pytest`, `npm test`, `npm run build`, `sam validate`, `pip-audit`, and `npm audit --audit-level=high`.
- [ ] Add `.github/workflows/deploy.yml` on `main` only, using GitHub OIDC. The role trust is `repo:Lakxya/WarmSignal:ref:refs/heads/main`. Pull requests do not receive deploy credentials.
- [ ] Protect the GitHub environment `dev` with a required reviewer.
- [ ] Scope the deploy role to this stack's resource types. One Lambda role per permission set: health, profiles, requests and inventory, allocation, assignment worker, notifications.
- [ ] Deploy stack `warmsignal-dev` in `ap-south-1`.
- [ ] Host the frontend from a private S3 bucket through CloudFront Origin Access Control. Block public access on the bucket.
- [ ] Set CORS to the CloudFront origin and `http://localhost:5173`.
- [ ] Set API throttling to 10 requests per second with a burst of 20.
- [ ] Set log retention to 7 days. Add one CloudWatch alarm on expiry-worker errors.
- [ ] Search Git history for access keys and tokens before the public demo.
- [ ] Walk `docs/security.md` section 10.

**Files:** `.github/workflows/ci.yml`, `.github/workflows/deploy.yml`, `infrastructure/template.yaml`, `docs/security.md` if a control changes.

**Tests:** a pull request run is green. A deploy from `main` updates only `warmsignal-dev`. An unauthenticated call to a protected route returns 401. The bucket policy denies non-CloudFront reads.

**Definition of done:** the exit criteria are met and the billing checklist is complete.

**Acceptance criteria:** A reviewed PR can pass CI and the approved deployment workflow can deploy the MVP.

## 11. Phase 9 — End-to-end testing and demo

**Objective:** The happy path and the recovery paths run once on the deployed `dev` stack, and the submission materials match what the system does.

**Owner:** Both.

**Dependencies:** Phase 8 deploy. Confirmed SNS subscription if the demo shows mail.

**Tasks:**
- [ ] Requester creates a request.
- [ ] Organisation adds matching inventory.
- [ ] Coordinator reviews and approves a match.
- [ ] Inventory is reserved exactly once. The approval response includes an assignment only when the follow-on assignment transaction created one. `assignment` is null when no volunteer is eligible. Replaying the same allocation key does not reserve again and does not create another attempt.
- [ ] Volunteer accepts an offer.
- [ ] Volunteer completes the delivery.
- [ ] Request becomes fulfilled and `reservedQty` drops once.
- [ ] A second test covers volunteer decline and a replacement attempt with unchanged reserved quantity.
- [ ] A third test covers the 15-minute deadline. Accept is rejected at the deadline. Reassignment creates the next attempt.
- [ ] A fourth test covers three unsuccessful attempts, `NEEDS_COORDINATOR`, rejection of a fourth assign call, and coordinator release.
- [ ] Verify `DeliveriesByRequest` shows every attempt and CloudWatch logs omit tokens.
- [ ] Update README demo steps if the UI labels differ.
- [ ] Keep the live demo under three minutes. Use a second seeded request if the expiry path is too slow to wait for on stage; the recorded test still uses the real 15-minute rule.
- [ ] Fill the AI-tool disclosure in the README before submission.

**Files:** `README.md`, demo seed notes. No production-only code path for shortening the 15-minute window.

**Tests:** the four scenarios above, recorded with request ids and the before/after quantities.

**Definition of done:** both developers have watched the same successful run, and the submission text matches it.

**Acceptance criteria:** The team can demonstrate the complete happy path and the important failure/recovery paths reliably.

## 12. Branch and pull-request workflow

Use four long-lived branches:

- `main` — stable reviewed source of truth.
- `lakshya` — Lakshya's working branch.
- `dinesh` — Dinesh's working branch.
- `frontend` — shared frontend work, with one designated editor at a time.

Workflow:

1. Start by fetching and merging the latest `main` into your own branch.
2. Work only in your assigned files.
3. Run relevant tests locally.
4. Commit and push to your own branch.
5. Open a pull request into `main`.
6. The other developer reviews the diff and test results.
7. Discuss and resolve feedback.
8. Merge only after both agree.
9. Both developers update their branches from the new `main`.

After a PR merge, Lakshya:

```bash
git fetch origin
git switch main
git pull origin main
git switch lakshya
git merge main
git push origin lakshya
```

Dinesh follows the same steps with `dinesh`.

Do not force-push shared branches. Coordinate before editing the same files.

## 13. Final MVP acceptance checklist

- [ ] Authentication works for all three groups.
- [ ] Coordinator permission is enforced server-side.
- [ ] Request ownership is enforced.
- [ ] Organisation inventory ownership is enforced.
- [ ] Matching uses region and item type.
- [ ] Coordinator approval is required before allocation.
- [ ] Allocation is atomic.
- [ ] Inventory cannot be oversold.
- [ ] Every delivery attempt is recorded.
- [ ] Volunteer acceptance is limited to 15 minutes.
- [ ] At most three attempts are created, including a coordinator-selected volunteer.
- [ ] Allocation writes no delivery row. Assignment does not change inventory quantities.
- [ ] Reassignment preserves the original resource reservation.
- [ ] Accept fails when `expiresAt <= now`, including when the worker has not run.
- [ ] Coordinator intervention after the third failure does not create another attempt. Release returns stock.
- [ ] Delivery completion updates inventory and request status.
- [ ] Expiry processing is idempotent.
- [ ] SNS subscriptions are confirmed.
- [ ] CI passes.
- [ ] Deployment uses OIDC, not stored AWS access keys.
- [ ] Demo and documentation are ready.
- [ ] The pre-deployment billing checklist is complete.
- [ ] Licence remains an open decision. Do not add a licence name during implementation.

## 14. Pre-implementation sign-off

Both developers sign before Phase 1 application code.

- [x] Lakshya — date: 2026-12-17
- [x] Dinesh — date: 2026-12-17

Signing means: the state machines, the four-table schema, the API, the 15-minute window, and the three-attempt cap are accepted as written. Open items in `docs/decisions.md` stay open.

## 15. Documentation consistency check

Read these against each other after any doc edit:

- README describes the same three roles, the same split between allocation and assignment, and the same three-attempt cap. It does not invent local commands before Phase 1.
- Status enums and dispatch values match in `architecture.md`, `data-model.md`, and `api.md`.
- Allocation and assignment are separate transactions in all three.
- Attempt cap is three, and `expiresAt` comparison matches (`>` to accept, `<=` to expire).
- Coordinator means `membershipRole = coordinator` on the same `organisationId`.
- SNS text describes subscription confirmation and a shared topic.
- Region `ap-south-1`, environment `dev`, and no root credentials.
- `decisions.md` unresolved list still includes the licence, credits verification, extra organisation members, per-user email, open-request expiry, and drop-off location.
