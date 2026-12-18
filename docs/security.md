# WarmSignal — Security

**Status:** MVP baseline for the `dev` stack in `ap-south-1`  
**Scope:** one hackathon environment on the account owner's AWS account. This is not a claim that the system is production-ready.

## 1. Trust boundaries

| Boundary | Rule |
|---|---|
| Browser | Untrusted. Role checks in the UI are only for navigation. |
| Cognito ID token | Proves `sub` and groups. It does not prove organisation membership or coordinator permission. |
| API Gateway | Validates the JWT signature, issuer, expiry, and `aud`. |
| Lambda | Enforces role, ownership, organisation, coordinator permission, and state transitions. |
| DynamoDB | Source of truth. Conditions are the last line against races. |
| SNS | Operational mail to confirmed subscribers. Not an authorisation channel. |
| GitHub Actions | Assumes a deploy role through OIDC. Pull-request workflows do not get that role. |
| Account root | Not used by developers, CI, or agents. |

The frontend is a public SPA client. The user-pool id, app client id, API URL, and region may ship in the bundle. The app client has no secret. No AWS access key belongs in the bundle, the repo, Git history, or a prompt to an AI tool.

## 2. Authentication and authorisation

- Email verification is on. The three groups are `Requester`, `Organisation`, and `Volunteer`.
- Handlers require exactly one of those groups and a profile role that matches it.
- First-call profile bootstrap (`GET /profiles/me`) sets `userId` from Cognito `sub`, derives `role` from the single valid group, resolves `displayName` from the trimmed Cognito `name` (1–80 characters) or otherwise the trimmed email prefix before `@` (1–80 characters)—returning `400 VALIDATION_ERROR` without creating the profile if neither is valid, without silent truncation—and leaves `region` initially unset (`null`).
- Server-side region prerequisite: Lambda handlers must reject `POST /requests` (Requester), `POST /inventory` (Organisation), and `POST /deliveries/{deliveryId}/accept` (Volunteer) with `400 VALIDATION_ERROR` (`"Set your region in your profile before performing this action."`) unless the caller's profile already has a valid `region` set through `PUT /profiles/me`. Frontend checks are UI guidance only, not authorization controls.
- Coordinator permission is `membershipRole = coordinator` on the profile, plus `organisationId` equal to the resource's organisation. It is not a Cognito group.
- The first organisation user becomes the coordinator of a new `organisationId`. Extra members are not issued in the MVP.
- Cross-organisation reads and writes return `404`.
- A caller who can already see a row but lacks coordinator permission receives `403`.
- `GET /health` is the only unauthenticated route.
- Tokens stay in `sessionStorage` for the Vite app. Logs must not include them.

## 3. IAM

- Humans use IAM users or roles with MFA. They do not use root.
- Each Lambda permission set has its own role: health, profiles, requests and inventory, allocation, assignment worker, notifications.
- Policies name the four table ARNs and the index ARNs they query. Allocation and completion roles may write the tables they transactionally update. The assignment role does not get `dynamodb:UpdateItem` on inventory quantities. The notification role is the only role with `sns:Publish` on `WarmSignal-dev-ops`.
- The GitHub OIDC role trusts `repo:Lakxya/WarmSignal:ref:refs/heads/main` and is attached to the GitHub environment `dev`, which requires a reviewer. The CI workflow on pull requests has no AWS credentials.
- CloudFormation actions for that role are limited to stack `warmsignal-dev`.

## 4. Data and input

- Stored personal data in the MVP is the Cognito profile (email at Cognito, not copied into DynamoDB logs), `displayName`, `region`, and `userId`. There is no phone number and no street address in the WarmSignal tables. Drop-off location is an open product decision in `decisions.md`.
- Item type is an enum. Quantity is an integer from 1 to 100. Region matches the pattern in `api.md`.
- State changes go through the transitions in `data-model.md`. Handlers do not accept a client-supplied status.
- Seed and demo records use fictional names.

## 5. Network and hosting

- API Gateway serves HTTPS only. CORS allows the CloudFront origin and `http://localhost:5173`. The allow-list does not use `*` with credentialed requests. The app sends the bearer token and does not use cookies.
- Stage throttle: 10 requests per second, burst 20.
- The frontend bucket has Block Public Access enabled. CloudFront uses Origin Access Control.
- Lambdas are not placed in a VPC. DynamoDB, SNS, Cognito, and CloudWatch are reached over AWS public HTTPS endpoints. That also avoids a NAT Gateway.

## 6. Secrets and configuration

- Table names, topic ARN, accept window, and attempt cap are Lambda environment variables set by SAM.
- `infrastructure/samconfig.toml` may contain the stack name and region. It must not contain credentials.
- `.env` files stay untracked. The existing `.gitignore` ignores `.env`. Phase 1 also ignores frontend env files.
- No secret is required for the Cognito SPA client.

## 7. Logging

Log request id, operation name, resource ids, state transition, and conditional-write failure codes.

Do not log ID tokens, access tokens, refresh tokens, authorization headers, emails, or full profile bodies.

Retention for the `dev` log groups is 7 days.

## 8. Dependency and pipeline checks

CI runs `pytest`, frontend tests and build, `sam validate`, `pip-audit`, and `npm audit --audit-level=high`. A critical finding in a direct dependency fails the check. The team can record an exception in the pull request when a transitive finding has no fixed version during the hackathon.

## 9. Threat model

| Abuse | Mitigation |
|---|---|
| Stolen ID token | Short-lived Cognito tokens, HTTPS only, tokens out of logs and out of `localStorage` |
| Caller acts on another user's request | `requesterId` checked against `sub`; mismatch returns 404 |
| Coordinator of organisation A approves organisation B | Profile `organisationId` compared with the proposal; transaction rechecks inventory `organisationId` |
| Member without coordinator permission approves | `membershipRole` checked on the server |
| Double reservation or oversell | Allocation transaction conditions on `OPEN`, proposal id, and `availableQty` |
| Retry creates a second request or a second reservation | Create key is `requestId`; approval key is stored on the request |
| Two volunteers assigned at once | `activeDeliveryId` swapped under a condition; volunteer `availability = AVAILABLE` |
| Accept after the 15-minute window | `expiresAt > now` on the base item |
| Worker retries create extra attempts | Expire condition plus `attemptCount < 3` plus the active-delivery lock |
| Reassignment decrements stock again | Assignment transactions do not include the inventory item |
| Fourth attempt, including a manual one | `ATTEMPT_LIMIT` and no assign route once `attemptCount` is 3 |
| Client posts `status: DELIVERED` | No status field is accepted; each transition has its own route |
| Topic receives a publish from outside the app | Topic policy allows the notification role only |
| Open self-signup floods the API | Email verification, quantity caps, stage throttle. The account owner can turn off sign-up and keep the demo users after the accounts are created |
| GitHub workflow steals cloud credentials | OIDC subject pinned to this repo and `main`; pull requests have no deploy role |
| Logs or the demo leak real people | Fictional seed data; log allow-list; no street address field |
| Forgotten stack keeps spending | Budget alerts at 10 and 25 USD, deletion task after the event. Alerts do not cap spend |

## 10. Security test checklist

Run these before the demo. Automated cases live in the backend tests named in `implementation-plan.md`. The rest are manual on `dev`.

- [ ] Missing and expired tokens receive 401.
- [ ] A requester cannot read another requester's request.
- [ ] An organisation user cannot read another organisation's inventory.
- [ ] A non-coordinator member path is absent in the MVP; a forged `membershipRole` in the body does not grant approval.
- [ ] Two concurrent approvals reserve at most the available quantity.
- [ ] Accept at `expiresAt` returns `ASSIGNMENT_EXPIRED`.
- [ ] The fourth assignment call returns `ATTEMPT_LIMIT`.
- [ ] Expiry and reassignment leave `availableQty` and `reservedQty` unchanged.
- [ ] Completion decreases `reservedQty` once.
- [ ] CloudWatch shows no `Authorization` header or token.
- [ ] S3 Block Public Access is on, and the object is readable through CloudFront.
- [ ] The GitHub deploy role is refused for a pull-request identity.
- [ ] `git log -p` search finds no `AKIA` access-key ids and no Cognito client secret.
