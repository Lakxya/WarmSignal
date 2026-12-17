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

## 2. Phase 0 — Repository and collaboration

**Owner:** Both

- [ ] Sync both working branches with `main`.
- [ ] Create and publish the `dinesh` branch from updated `main`.
- [ ] Confirm `lakshya` and `dinesh` both track their matching remote branches.
- [ ] Update `.gitignore` for `.env`, `node_modules/`, `dist/`, `.aws-sam/`, Python caches, and virtual environments.
- [ ] Agree that no agent or developer pushes directly to `main`.
- [ ] Agree on file ownership and API contract.
- [ ] Create the documentation files in `docs/`.

**Exit criteria:** Both developers can commit and push to their own branches and open pull requests into `main`.

## 3. Phase 1 — Project skeleton and local development

**Owner:** Dinesh for backend; Lakshya for frontend and infrastructure skeleton.

- [ ] Create Python virtual environment and backend dependencies.
- [ ] Create Lambda handler, service, repository, and common modules.
- [ ] Add Pytest and basic tests.
- [ ] Create Vite React application.
- [ ] Add Tailwind and application routing.
- [ ] Build shared navigation and role-aware dashboard shell.
- [ ] Add initial SAM template and validate it.
- [ ] Add environment configuration without committing secrets.
- [ ] Add local run instructions to README.

**Exit criteria:** Frontend and backend run locally; SAM template validates.

## 4. Phase 2 — Authentication and profiles

**Owner:** Lakshya for Cognito infrastructure; Dinesh for profile API.

- [ ] Create Cognito user pool and app client.
- [ ] Configure three groups: `Requester`, `Organisation`, `Volunteer`.
- [ ] Define profile fields and organisation membership.
- [ ] Implement `membershipRole = coordinator`.
- [ ] Implement `GET /profiles/me`.
- [ ] Implement permitted profile updates.
- [ ] Add JWT authorizer to API Gateway.
- [ ] Test unauthenticated, authenticated, and unauthorised access.

**Exit criteria:** Each test user can sign in and the API identifies their role and profile correctly.

## 5. Phase 3 — Requests and inventory

**Owner:** Dinesh

- [ ] Implement Profiles, Requests, and Inventory repository operations.
- [ ] Implement request creation and retrieval.
- [ ] Implement inventory creation and retrieval.
- [ ] Implement organisation ownership checks.
- [ ] Add request and inventory validation.
- [ ] Add pagination for list endpoints.
- [ ] Add tests for invalid quantities, unsupported item types, and cross-organisation access.

**Exit criteria:** A requester can create a request and an organisation can manage its own inventory.

## 6. Phase 4 — Matching and atomic allocation

**Owner:** Dinesh; Lakshya reviews transaction and IAM integration.

- [ ] Implement region and item-type matching.
- [ ] Return eligible inventory candidates without reserving stock.
- [ ] Implement coordinator permission checks.
- [ ] Implement atomic allocation with `TransactWriteItems`.
- [ ] Create the initial delivery attempt during allocation.
- [ ] Add idempotency handling.
- [ ] Test concurrent approval attempts.
- [ ] Test insufficient inventory.
- [ ] Test duplicate API requests.
- [ ] Verify inventory cannot become negative.

**Exit criteria:** A request can be approved once, and inventory is reserved exactly once.

## 7. Phase 5 — Volunteer assignment and reassignment

**Owner:** Dinesh; Lakshya reviews scheduled execution and permissions.

- [ ] Implement volunteer availability and assignment locks.
- [ ] Implement eligible volunteer selection by region.
- [ ] Exclude previously attempted volunteers.
- [ ] Create delivery attempt records with 15-minute expiry.
- [ ] Implement accept and decline endpoints.
- [ ] Implement EventBridge scheduled invocation.
- [ ] Implement the expiry worker.
- [ ] Make expiry and reassignment idempotent.
- [ ] Enforce the maximum of three automatic attempts.
- [ ] Set `NEEDS_COORDINATOR` after three unsuccessful attempts or when no eligible volunteer is available.
- [ ] Implement coordinator-directed reassignment.
- [ ] Test that reassignment never changes inventory quantities.
- [ ] Test simultaneous accept and expiry attempts.

**Exit criteria:** An expired offer can be reassigned safely without duplicate stock reservation or duplicate active assignments.

## 8. Phase 6 — Delivery completion and notifications

**Owner:** Dinesh for delivery state; Lakshya for SNS integration.

- [ ] Implement delivery completion.
- [ ] Release volunteer assignment lock on completion.
- [ ] Decrease reserved inventory on successful completion.
- [ ] Mark request fulfilled when its required quantity is delivered.
- [ ] Create SNS topic and email subscriptions.
- [ ] Confirm all intended email subscriptions.
- [ ] Publish minimal operational notifications.
- [ ] Test notification failures without corrupting application state.

**Exit criteria:** A volunteer can complete a delivery and the system records the final state correctly.

## 9. Phase 7 — Frontend and integration

**Owner:** Lakshya, with Dinesh supporting API integration.

- [ ] Build requester dashboard.
- [ ] Build organisation inventory dashboard.
- [ ] Build coordinator approval and dispatch queue.
- [ ] Build volunteer assignment dashboard.
- [ ] Connect Cognito authentication.
- [ ] Connect frontend API calls.
- [ ] Display request, inventory, and delivery status.
- [ ] Add loading, empty, and error states.
- [ ] Test role-specific navigation and access.
- [ ] Use fictional demo data only.

**Exit criteria:** All three user roles can complete their intended workflows through the UI.

## 10. Phase 8 — CI/CD, security and deployment

**Owner:** Lakshya

- [ ] Add GitHub Actions CI workflow.
- [ ] Run backend tests on pull requests.
- [ ] Run frontend build on pull requests.
- [ ] Run `sam validate` on infrastructure changes.
- [ ] Configure AWS IAM OIDC role for GitHub Actions.
- [ ] Restrict the deployment role to required resources and actions.
- [ ] Deploy the `dev` stack to `ap-south-1`.
- [ ] Configure frontend S3 and CloudFront.
- [ ] Configure CORS and API throttling.
- [ ] Configure CloudWatch log retention.
- [ ] Verify S3 public access is blocked.
- [ ] Verify no secrets or credentials are in Git history.
- [ ] Verify AWS budget alerts and credit expiry.

**Exit criteria:** A reviewed PR can pass CI and the approved deployment workflow can deploy the MVP.

## 11. Phase 9 — End-to-end testing and demo

**Owner:** Both

- [ ] Requester creates a request.
- [ ] Organisation adds matching inventory.
- [ ] Coordinator reviews and approves a match.
- [ ] Inventory is reserved exactly once.
- [ ] Volunteer accepts an offer.
- [ ] Volunteer completes the delivery.
- [ ] Request becomes fulfilled.
- [ ] A second test covers volunteer decline.
- [ ] A third test covers 15-minute expiry and reassignment.
- [ ] A fourth test covers three unsuccessful attempts and coordinator intervention.
- [ ] Verify audit history and CloudWatch logs.
- [ ] Prepare README and architecture diagram.
- [ ] Prepare a demo script under three minutes.
- [ ] Record and review the demo video.
- [ ] Disclose AI assistance as required by event rules.

**Exit criteria:** The team can demonstrate the complete happy path and the important failure/recovery paths reliably.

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
- [ ] At most three automatic attempts are created.
- [ ] Reassignment preserves the original resource reservation.
- [ ] Coordinator intervention works after the automatic limit.
- [ ] Delivery completion updates inventory and request status.
- [ ] Expiry processing is idempotent.
- [ ] SNS subscriptions are confirmed.
- [ ] CI passes.
- [ ] Deployment uses OIDC, not stored AWS access keys.
- [ ] Demo and documentation are ready.