# WarmSignal — Architecture Decisions

Approved decisions are frozen for the MVP. Do not reopen them during implementation unless both developers agree and update `architecture.md`, `data-model.md`, and `api.md` together.

Unresolved items are listed at the end. They are not silent defaults.

## Approved

### AWS account, region, and environment

- **Decision:** Use the account owner's AWS account with explicit permission. The owner remains responsible for the account. Region `ap-south-1`. One `dev` environment. Stack name `warmsignal-dev`. Root credentials are not used.
- **Reason:** The hackathon runs on that shared account, and Mumbai is the agreed region.
- **Alternatives:** A separate AWS account. Multiple regions. A `prod` stack.
- **Consequences:** Credits, bills, and service quotas are the owner's. A budget alert is required before deploy and does not stop charges. All resources stay in one region.

### Three roles, coordinator on the organisation

- **Decision:** Cognito groups `Requester`, `Organisation`, and `Volunteer`. A coordinator is an organisation profile with `membershipRole = coordinator`. There is no platform-wide coordinator group.
- **Reason:** The approved product rule keeps coordination inside the organisation that owns the inventory.
- **Alternatives:** A fourth Cognito group. A single admin who can approve every organisation.
- **Consequences:** Every approval, manual assignment, and release compares `profile.organisationId` with the resource. The API returns 404 when the organisation does not match.

### One group per user

- **Decision:** A token must contain exactly one of the three groups, and `profile.role` must match it.
- **Reason:** The profile schema stores one role. Mixed roles would bypass the ownership rules.
- **Alternatives:** Allow a person to hold requester and volunteer together.
- **Consequences:** Demo users who need two perspectives use two accounts.

### Organisation bootstrap

- **Decision:** The first `GET /profiles/me` for an organisation user creates `organisationId` and sets `membershipRole = coordinator`. The value `member` is reserved and unused.
- **Reason:** Someone in the organisation must be allowed to approve, and the MVP has no invite flow.
- **Alternatives:** A platform admin assigns coordinators. Self-serve promotion.
- **Consequences:** Multi-member organisations are a data-model possibility (`ProfilesOrganisationIndex`) and have no API yet. See unresolved items.

### Automatic match, human approval

- **Decision:** Creating a request runs matching in that Lambda. The match is a proposal stored on the request. Inventory changes only when a coordinator of `proposedOrganisationId` approves. One request uses one inventory row. Selection is the highest `availableQty`, then `inventoryId` ascending, skipping dismissed ids.
- **Reason:** The approved rule is automatic matching by region and item type, followed by coordinator approval.
- **Alternatives:** A coordinator searches and picks any row. A second matching microservice or queue.
- **Consequences:** Proposals can go stale. The allocation transaction rechecks quantity, region, item type, and organisation. Dismissing a proposal reserves nothing and tries the next row.

### Allocation and assignment are separate transactions

- **Decision:** The allocation transaction reserves stock and sets `ALLOCATED` / `ASSIGNING`. A later transaction creates the delivery attempt. A failure of the second step leaves the reservation in place and does not reserve again.
- **Reason:** The approved design treats reservation and volunteer assignment as different concepts. Putting the volunteer write inside allocation would roll back a valid reservation when nobody is free, and a retry could reserve twice if the split were only partial.
- **Alternatives:** One transaction that also creates attempt 1. That was the earlier draft and is withdrawn.
- **Consequences:** The worker recovers `ASSIGNING` requests with no active delivery. Operators must understand that `ALLOCATED` does not always mean a volunteer has been offered yet.

### Fifteen minutes and three attempts

- **Decision:** `expiresAt` is 15 minutes after the server creates the attempt. Accept requires `expiresAt > now`. Expire requires `expiresAt <= now`. At most three delivery rows per request. Decline and timeout consume the attempt already counted at creation. A coordinator-named volunteer uses the same counter and the same window. After the third failure, `assignmentBlockReason = ATTEMPT_LIMIT` and no further attempt is created. The reservation stays until the coordinator releases it or the delivery completes.
- **Reason:** These numbers and the intervention rule are approved project decisions.
- **Alternatives:** A fourth manual attempt. The earlier draft allowed coordinator attempts outside the cap. That alternative is withdrawn. DynamoDB TTL as the timer is rejected because TTL is not a precise clock.
- **Consequences:** The EventBridge minute schedule can start reassignment up to about a minute late. The accept API still enforces the original deadline. Tests inject the clock and do not deploy a shorter window.

### Active-delivery lock

- **Decision:** `activeDeliveryId` on the request changes only in the assignment transaction, under a condition that it is empty or equal to the attempt being replaced. Expiry does not clear it first.
- **Reason:** Two workers, or a worker and a coordinator, must not create two pending offers.
- **Alternatives:** A second lock table. Scanning all deliveries for an active row.
- **Consequences:** Recovery logic has to understand a pointer at an expired attempt. That pointer is intentional.

### Four DynamoDB tables

- **Decision:** `Profiles`, `Requests`, `Inventory`, and `Deliveries`, on-demand, with the keys and indexes in `data-model.md`.
- **Reason:** One allocation per request fits on the request row. Attempts are many and must be kept for audit. Idempotency fits on `requestId` and `allocationIdempotencyKey`.
- **Alternatives:** A single table. A fifth `Allocations` or `Idempotency` table.
- **Consequences:** Eleven GSIs, each tied to an access pattern in `data-model.md` section 10. GSI reads are eventually consistent. The region-item inventory query filters quantity in Lambda and assumes a small partition.

### Item catalogue

- **Decision:** `BLANKETS`, `WARM_CLOTHING`, `FOOD_PACKS`. Quantity 1 to 100. Region pattern as in `api.md`.
- **Reason:** The existing data model already fixed the catalogue. The numeric cap is the input-validation bound for the MVP.
- **Alternatives:** Free-text items. A larger catalogue.
- **Consequences:** New item types are a coordinated doc and validation change, not a new service.

### Notifications

- **Decision:** One SNS topic, `WarmSignal-dev-ops`, email protocol only. Subscribers must confirm the AWS link. The topic is a shared operational inbox, not per-user mail. Messages fire for allocation reserved, coordinator intervention, and delivery completed, and only after `lastNotifiedEventKey` is stored. No SMS.
- **Reason:** SNS email is the approved channel, and SNS does not send unconfirmed or per-recipient transactional mail by itself.
- **Alternatives:** SMS. Amazon SES for individual mail. Publishing the user's address with no confirmation step.
- **Consequences:** Volunteers learn about offers in the app. A crash after the key write and before publish can drop one email. Duplicate mail is the case the key is there to avoid. SES stays out of the MVP.

### HTTP API and ID token

- **Decision:** API Gateway HTTP API with a JWT authorizer. The browser sends the Cognito ID token so `aud` matches the app client. The client has no secret. Hosted UI uses authorization code with PKCE. Tokens live in `sessionStorage`.
- **Reason:** The ID token carries `aud`, which is what the HTTP API audience check expects. Access tokens carry `client_id` instead.
- **Alternatives:** REST API and usage plans. Amplify. Access-token authorizer.
- **Consequences:** Lakshya configures the authorizer for the ID token. API throttling is 10 rps with burst 20.

### Compute and libraries

- **Decision:** Python 3.12 Lambda, plain handlers, `boto3` from the runtime, pytest, and a fake conditional-write repository for tests. No web framework, no Amplify, no LocalStack, no VPC, no NAT, no Redis, no EKS.
- **Reason:** The workflow fits a few functions and a test double that understands conditions.
- **Alternatives:** AWS Lambda Powertools, a container service, LocalStack.
- **Consequences:** Logging and validation are small modules under `backend/src/common/`.

### Frontend hosting

- **Decision:** Private S3 bucket, CloudFront with Origin Access Control, Block Public Access enabled. No custom domain and no WAF for the MVP.
- **Reason:** The approved hosting stack, without the costs that do not change the demo.
- **Alternatives:** Public S3 website hosting. Amplify Hosting. A custom domain and WAF.
- **Consequences:** SPA routing must be configured on CloudFront in Phase 8. CORS lists that origin and localhost.

### CI/CD

- **Decision:** Pull requests run tests and `sam validate`. Deploy runs from `main` through GitHub OIDC into role trust `repo:Lakxya/WarmSignal:ref:refs/heads/main`, with a required reviewer on the `dev` environment. No long-lived AWS keys in GitHub.
- **Reason:** The account is shared, and direct deploy keys are easy to leak.
- **Alternatives:** IAM access keys stored as GitHub secrets. Local `sam deploy` as the normal path.
- **Consequences:** A local deploy, if OIDC is blocked, still uses a named IAM user with MFA, never root, and is an exception rather than the default.

### Git branches

- **Decision:** `main` receives changes only through reviewed pull requests. Long-lived branches are `lakshya`, `dinesh`, and `frontend`. One person edits the frontend branch at a time. Agents do not merge or push `main`.
- **Reason:** Two developers share one stack and one account.
- **Alternatives:** Trunk-based commits straight to `main`.
- **Consequences:** The commands in `implementation-plan.md` section 12 are the sync method. Force-push of shared branches is out of bounds.

### Cancellation

- **Decision:** A requester may cancel only an `OPEN` request. A coordinator may release an `ALLOCATED` request only while the active attempt is absent, pending, expired, or declined. Accept, in-transit, and delivered cannot be released. Release returns reserved stock once.
- **Reason:** The earlier docs required a cancellation rule and did not define it. Open requests have no reservation. Accepted work should finish through delivery.
- **Alternatives:** Requesters cancel after stock is reserved. Coordinators recall an accepted delivery.
- **Consequences:** The release route returns `ILLEGAL_TRANSITION` after accept.

### Optional in-transit state

- **Decision:** `IN_TRANSIT` is a legal step from `ACCEPTED` to `DELIVERED`. The first demo UI may skip the button. Deliver still accepts both `ACCEPTED` and `IN_TRANSIT`.
- **Reason:** The existing lifecycle included the state and already allowed a direct completion.
- **Alternatives:** Remove `IN_TRANSIT` from the schema.
- **Consequences:** The route exists in `api.md` even if the first screens hide it.

### Cost posture

- **Decision:** On-demand DynamoDB, HTTP API, one minute schedule, 7-day logs, one error alarm, budget notifications at 10 and 25 USD. No NAT, SMS, WAF, or custom domain.
- **Reason:** Those omitted services are the ones that add a standing charge without helping the demo.
- **Alternatives:** Provisioned DynamoDB, a private VPC, Shield Advanced, AWS WAF.
- **Consequences:** Before the first deploy the team completes the billing checklist in the implementation plan. Credits are verified there. They are not assumed to apply to every service.

## Unresolved

These are open on purpose.

| Item | Why it is open | What implementation should do |
|---|---|---|
| Software licence | The team has not chosen one. `LICENSE` is an empty committed file. | Leave the file empty. Do not write MIT, Apache, or any other name into the repo. |
| Credit coverage | The account owner's credits were not inspected, and credits often exclude services. | Complete the pre-deployment billing checklist before creating resources. |
| Additional organisation members | The schema can store them. There is no invite or membership API. | Ship with one coordinator user per organisation. |
| Per-user email | SNS confirmed subscriptions on one topic cannot act as private transactional mail. | Keep volunteers and requesters on in-app status. Revisit SES only as a later project. |
| Expiry of unmatched `OPEN` requests | Only assignment attempts have an approved deadline. | Leave open requests until the requester cancels them or a coordinator approves one. |
| Drop-off location | Tables store a region code, `displayName`, and item quantity. They do not store a street address or a meeting point. | Do not invent the field during a feature phase. A realistic hand-off needs a product decision before Phase 3 if the demo must show where goods go. Adding one string later does not require a new key. |
| In-transit button on the demo UI | The API allows the transition. | Phase 7 may hide the control. |

No unresolved item above authorises a fourth assignment attempt, a second inventory decrement, SMS, a NAT Gateway, or a platform-wide coordinator.
