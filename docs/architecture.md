# WarmSignal — System Architecture

**Status:** Approved for MVP implementation  
**Region:** AWS Asia Pacific (Mumbai), `ap-south-1`  
**Backend runtime:** Python 3.12  
**Infrastructure:** AWS SAM

## 1. Purpose

WarmSignal connects people and shelters requesting winter essentials with organisations that have available inventory and volunteers who can deliver those resources.

The platform must provide reliable request handling, inventory reservation, coordinator approval, volunteer assignment, expiry and reassignment, and an auditable delivery lifecycle.

The AWS account is the account owner's (Lakshya's brother's), used with the owner's permission. The owner remains responsible for the account. Development and deployment use least-privilege IAM. Root credentials are never used for development, deployment, CI, or agents. One region (`ap-south-1`) and one environment (`dev`) are the whole MVP footprint.

## 2. Architecture

The application uses a serverless architecture:

- React + Vite + Tailwind frontend.
- Amazon Cognito for user authentication.
- API Gateway HTTP API with a Cognito-compatible JWT authorizer.
- Python 3.12 AWS Lambda functions for business logic.
- Four DynamoDB tables: Profiles, Requests, Inventory, Deliveries.
- Amazon EventBridge to trigger periodic assignment-expiry processing.
- Amazon SNS for email notifications to confirmed subscribers.
- Amazon S3 and CloudFront for frontend hosting.
- AWS SAM for infrastructure as code.
- GitHub Actions for CI/CD using AWS OIDC federation.
- Amazon CloudWatch for logs and monitoring.

All AWS resources are deployed in `ap-south-1` unless a service requires otherwise.

| Component | Responsibility |
|---|---|
| React app | Role-specific screens. Sends the Cognito ID token. Holds no AWS credentials. |
| Cognito | Sign-in, email verification, and the three groups. |
| HTTP API | TLS, JWT validation, throttling, CORS. |
| Lambda | Matching, allocation, assignment, expiry, validation, authorisation. |
| DynamoDB | Source of truth for profiles, requests, inventory, and delivery attempts. |
| EventBridge | Invokes the expiry worker every minute. |
| SNS | Email to confirmed operational subscriptions after state is saved. |
| S3 + CloudFront | Hosts the built frontend. The bucket is private. |
| GitHub Actions | Tests on pull requests. Deploy from `main` through OIDC. |
| CloudWatch | Logs and a small set of error alarms. |

```mermaid
flowchart LR
  people[Requesters organisations volunteers]
  ui[React_Vite_Tailwind]
  cognito[Cognito]
  api[HTTP_API]
  fn[Lambda]
  db[DynamoDB]
  clock[EventBridge]
  mail[SNS_email]
  cdn[CloudFront_S3]
  people --> ui
  ui --> cdn
  ui --> cognito
  ui --> api
  api --> fn
  clock --> fn
  fn --> db
  fn --> mail
```

## 3. User roles and permissions

### Requester
- Create a resource request.
- View their own requests.
- View request and delivery progress.
- Cancel an eligible request.

### Organisation
- Manage its own inventory.
- View relevant requests and proposed matches.
- View its organisation's allocations.
- Manage organisation-level operational information.

### Organisation coordinator
A coordinator is an organisation member whose profile has `membershipRole = coordinator`. Coordinator is not a fourth Cognito group and not a platform-wide role.

Cognito groups are `Requester`, `Organisation`, and `Volunteer`. The profile stores the same role as `REQUESTER`, `ORGANISATION`, or `VOLUNTEER`. The API reads the group from the ID token and loads the profile by `sub`. The two must agree. A caller with multiple groups is rejected until the pool configuration is corrected. First-time profile bootstrap resolves `displayName` from the trimmed Cognito `name` (1–80 characters) or otherwise the trimmed email prefix before `@` (1–80 characters), returning `400 VALIDATION_ERROR` without creating the profile if neither is valid, and leaves `region` unset until the user sets it through `PUT /profiles/me`. Volunteer index attributes (`volunteerPk`, `volunteerSk`) are omitted while `region` is unset and populated per `data-model.md` once a valid `region` is saved.

In addition to organisation permissions, a coordinator can:
- Approve a proposed allocation for their own organisation, or dismiss that proposal so the matcher can try another organisation.
- Review the audit trail of assignment attempts.
- Choose a volunteer when automation finds nobody eligible and fewer than three attempts exist.
- Release the reservation after the three-attempt limit, or earlier when the organisation cannot proceed.

A coordinator cannot approve, assign, or release another organisation's inventory or requests. The organisation id is taken from the caller's profile, never from the request body.

Coordinator permission must be checked by the backend against the authenticated user's profile and organisation membership.

### Volunteer
- View assignment offers addressed to them.
- Accept or decline an offer.
- View their active deliveries.
- Update delivery progress.
- Mark a delivery as delivered, subject to server-side validation.

The backend must never trust a role, user ID, organisation ID, or permission supplied only in the request body.

## 4. Request and delivery lifecycles

Resource allocation and volunteer assignment are different operations. Allocation reserves inventory and moves the request to `ALLOCATED`. Assignment creates a delivery attempt for one volunteer. Expiry and reassignment replace the attempt and leave the reservation unchanged.

Request lifecycle:

`OPEN → ALLOCATED → FULFILLED`

`CANCELLED` is allowed from `OPEN` by the requester. A coordinator of the allocated organisation may cancel an `ALLOCATED` request when the active attempt is absent, still pending, expired, or declined. That cancellation returns `reservedQty` to `availableQty`. Once a volunteer has accepted, the request is completed through delivery rather than release.

Dispatch state is separate from request state:

- `READY` — request is `OPEN` and nothing is reserved.
- `ASSIGNING` — inventory is reserved and the system may hold one active attempt.
- `NEEDS_COORDINATOR` — reserved, and either no eligible volunteer exists or three attempts have failed.
- `COMPLETED` — the reserved quantity has been delivered.
- `CANCELLED` — the request was cancelled and any reservation was released.

A request stays `ALLOCATED` while dispatch is `ASSIGNING` or `NEEDS_COORDINATOR`. An expired or declined attempt does not release stock.

Delivery attempt lifecycle:

`PENDING_ACCEPTANCE → ACCEPTED → IN_TRANSIT → DELIVERED`

Other terminal states:

- `EXPIRED`
- `DECLINED`
- `CANCELLED`

`IN_TRANSIT` is optional for the first demo. A delivery can move from `ACCEPTED` directly to `DELIVERED`. The API still accepts the intermediate transition so the stored history stays valid if the screen is added.

Each assignment attempt is a separate record. Later attempts do not overwrite earlier ones.

Allowed transitions, and who may cause them, are tabulated in `data-model.md`. Handlers reject any other transition.

## 5. Matching and allocation

The MVP matches requests and inventory using:

1. Region compatibility.
2. Item type compatibility.
3. Available quantity greater than or equal to the requested quantity.
4. Organisation eligibility.

Matching runs inside the request-creation handler. It queries inventory for the same region and item type, keeps rows with enough `availableQty`, skips inventory ids the coordinator has already dismissed, and selects the largest `availableQty` (ties broken by `inventoryId` ascending). The chosen row is stored on the request as a proposal. The proposal reserves nothing.

An organisation coordinator of `proposedOrganisationId` must approve that proposal before inventory is reserved. Dismissing a proposal stores the inventory id in `rejectedInventoryIds` and runs the matcher again. Dismissing reserves nothing.

For the MVP, one request is allocated from one inventory record. Request `quantity` is immutable after creation.

### Atomic allocation

Allocation uses DynamoDB `TransactWriteItems`. The transaction does not create a delivery and does not choose a volunteer. Those belong to assignment, because a missing volunteer must not roll back a correct reservation and a retry must not reserve twice.

The transaction:

1. Confirms the request is still `OPEN` and the proposal still points at this inventory row.
2. Confirms `availableQty` is sufficient and that the row's region, item type, and organisation match the proposal.
3. Decreases `availableQty` and increases `reservedQty` by the request quantity.
4. Sets the request to `ALLOCATED`, dispatch state to `ASSIGNING`, and records the allocated inventory, organisation, and quantity.

If any condition fails, none of the writes are applied. A repeated approval with the same `Idempotency-Key` returns the allocation already stored and, when one exists, the current delivery. That replay does not start another allocation transaction and does not create another attempt. A repeated approval with a different key, after the request is no longer `OPEN`, returns a conflict.

The handler then starts assignment as a second transaction. If that second step fails or the Lambda stops after the first transaction, the reservation remains and `activeDeliveryId` stays empty. Replaying the approval key does not repair that gap. The expiry worker's recovery query picks up `ASSIGNING` requests and continues assignment without touching inventory.

## 6. Volunteer assignment and reassignment

Each attempt has a 15-minute acceptance window, measured by `expiresAt` on the delivery row. The accept handler compares that timestamp with the Lambda clock. The volunteer cannot accept at or after `expiresAt`, even when the worker has not run yet.

The maximum is three assignment attempts for a request. An attempt counts when its delivery row is created. Decline and expiry do not increment the counter again. Coordinator-selected volunteers use the same counter, the same 15-minute window, and the same audit record. There is no fourth attempt.

For automated assignment:
- Find an eligible volunteer in the request's region: role `VOLUNTEER`, availability `AVAILABLE`, and no `currentAssignmentId`.
- Exclude volunteers already listed on the request.
- In one transaction, move that volunteer to `OFFERED`, set `currentAssignmentId`, increment `attemptCount`, append the volunteer id, set `activeDeliveryId` to the new delivery id, and put the `PENDING_ACCEPTANCE` row with `expiresAt`.
- The request condition requires `attemptCount` to equal the value just read and to be less than 3, and `activeDeliveryId` to be absent or equal to the attempt being replaced. Two workers cannot create two active attempts.

If a volunteer declines or the offer expires:
- Conditionally mark that attempt `DECLINED` or `EXPIRED` and remove its expiry-index attributes.
- Release the volunteer lock only when `currentAssignmentId` still equals this delivery.
- Leave `availableQty` and `reservedQty` unchanged.
- Keep `activeDeliveryId` on the expired or declined attempt until the replacement transaction swaps it. That pointer is the lock that stops a second reassignment.
- If `attemptCount` is still below 3, create the next attempt.
- If no eligible volunteer exists, or `attemptCount` is already 3, set dispatch to `NEEDS_COORDINATOR` and set `assignmentBlockReason` to `NO_ELIGIBLE_VOLUNTEER` or `ATTEMPT_LIMIT`.

While the reason is `NO_ELIGIBLE_VOLUNTEER` and `attemptCount` is below 3, the coordinator may name an eligible volunteer. That choice creates the next normal attempt. While the reason is `ATTEMPT_LIMIT`, the coordinator's in-product actions are to inspect the three attempts and, if they choose, release the reservation. Releasing cancels the request and returns stock. It does not create another offer.

### Expiry worker

EventBridge invokes the worker on `rate(1 minute)`. The function timeout is 60 seconds and its reserved concurrency is 1. A second invocation that still overlaps the first is safe because every write is conditional.

The 15-minute rule is enforced on accept. The one-minute schedule only bounds how late reassignment starts. DynamoDB TTL is not the scheduler. TTL is not used on delivery rows.

For each due offer the worker:

1. Queries the sparse pending-expiry index for `expiresAt` less than or equal to the current UTC second.
2. Expires that delivery only if it is still `PENDING_ACCEPTANCE` and `expiresAt <= now`. A duplicate invocation fails that condition and does not expire the row twice. It does not abandon the request: the `ASSIGNING` scan below still resumes reassignment when the active attempt is already `EXPIRED` or `DECLINED` and no replacement exists.
3. Releases the volunteer when `currentAssignmentId` still matches.
4. Reads `attemptCount`. Below 3, it runs the assignment transaction and does not update inventory. At 3, it sets `NEEDS_COORDINATOR` and `ATTEMPT_LIMIT`.
5. Relies on the new delivery row as the audit record. The expired row remains.

The worker then queries requests whose dispatch index says `ASSIGNING`. For each row it loads `activeDeliveryId`:

- Empty: start or resume the first assignment. Inventory is already reserved.
- `PENDING_ACCEPTANCE` and not yet due: leave it.
- `EXPIRED` or `DECLINED`: continue reassignment or coordinator intervention.
- `ACCEPTED`, `IN_TRANSIT`, or `DELIVERED`: leave it.

GSI queries are eventually consistent, so a just-created offer can wait until the next minute. Accept and expire never trust the index alone; they condition on the base table.

## 7. Data storage

Use four on-demand DynamoDB tables:

- `Profiles`
- `Requests`
- `Inventory`
- `Deliveries`

Use stable IDs and ISO-8601 UTC timestamps. Store quantities as integers. Use conditional writes and transactions for critical state changes.

The detailed key schema, indexes, conditions, and state tables are documented in `data-model.md`. The HTTP contract is `api.md`. Threats and IAM are `security.md`. Approved and still-open choices are `decisions.md`.

There is no fifth table. A request has at most one allocation, so the allocation attributes live on the request. Every attempt is a row in `Deliveries`. Idempotency for create-request uses the caller key as `requestId`. Idempotency for approval is an attribute on the request.

## 8. API and authentication

API Gateway HTTP API uses a JWT authorizer connected to Cognito. The browser sends the Cognito ID token. The authorizer checks the issuer and the `aud` claim against the app client id. Access tokens are not accepted: Cognito access tokens carry `client_id` rather than `aud`, and the HTTP API audience check would not match them.

The SPA app client has no client secret.

Lambda handlers must additionally verify:
- The caller's role.
- That the caller's profile `region` is set via `PUT /profiles/me` before creating requests (`POST /requests`), publishing inventory (`POST /inventory`), or accepting delivery offers (`POST /deliveries/{deliveryId}/accept`), returning `400 VALIDATION_ERROR` otherwise.
- Ownership of the requested resource.
- Organisation membership.
- Coordinator permission where required.
- Whether the requested state transition is valid.

The API must validate input types, lengths, enum values, quantities, region identifiers, and state transitions.

The frontend must never be given AWS credentials.

## 9. Notifications

Use one SNS topic, `WarmSignal-dev-ops`, for operational email to confirmed subscriptions.

SNS does not deliver to an address just because the address is in a user profile. For the email protocol, someone must subscribe the address and the recipient must open the AWS confirmation link. Unconfirmed subscriptions receive nothing. Confirmation links expire after three days; a missed link means the address must be subscribed again. Pending and confirmed subscriptions are managed in the AWS console or by the deploy tooling, and the team should keep the confirmed list to the hackathon inboxes that actually need operational mail.

Publishing to this shared topic sends the same message to every confirmed subscriber. It is not a private per-volunteer or per-requester mailbox. The MVP messages are allocation reserved, delivery completed, and coordinator intervention required. Each message contains an id and a short status, plus a link to the app, and omits tokens, phone numbers, and street addresses. Volunteers and requesters see their own state in the app after they sign in.

The handler writes state first. It then sets `lastNotifiedEventKey` with a condition that the key changed, and publishes only after that update succeeds. A retry therefore skips a second email. A crash after the key is stored and before publish can drop that email. DynamoDB remains authoritative either way. SES would be a later project if individual transactional mail becomes a requirement.

Notifications are not the source of truth. DynamoDB state remains authoritative.

## 10. Security

- Use Cognito authentication and API JWT authorization.
- Enforce resource ownership and role permissions inside Lambda.
- Use least-privilege IAM roles for each function.
- Use GitHub Actions OIDC; do not store long-lived AWS access keys in GitHub.
- Never use root credentials in development tools or agents.
- Block public access to the frontend S3 bucket.
- Use CloudFront Origin Access Control for S3 access.
- Restrict CORS to the deployed frontend origin.
- Configure API throttling where appropriate.
- Validate every state transition server-side.
- Do not log passwords, JWTs, access tokens, or unnecessary personal data.
- Use fictional seed data in the public demo.
- Enable MFA for the AWS account owner.
- Keep secrets out of Git and repository history.

## 11. Observability

Use CloudWatch logs and metrics.

Log:
- Request and delivery IDs.
- Operation names.
- State transitions.
- Conditional-write failures.
- Assignment attempts and expiry outcomes.
- Unexpected exceptions.

Do not log authentication tokens or sensitive user data.

Use a short log retention period for the hackathon environment, such as seven days.

## 12. Deployment and cost controls

- Use one AWS region: `ap-south-1`.
- Use one `dev` environment for the hackathon MVP.
- Use DynamoDB on-demand capacity.
- Avoid NAT Gateways, SMS, WAF, custom domains, and other nonessential paid services.
- Set AWS Budget alerts before deploying.
- Remember that budget alerts are notifications, not hard spending limits.
- Verify available AWS credits and their expiry.
- Delete the stack and unused resources after the event, once evidence and demo assets are safely retained.

## 13. Out of scope for MVP

- Multi-item requests and split allocations.
- Real payment processing.
- SMS notifications.
- Public volunteer tracking or live GPS.
- Complex route optimisation.
- Multi-region deployment.
- Production-grade disaster recovery.
- A native mobile application.

## 14. Definition of done

The MVP is complete when a requester can submit a request, an organisation can add inventory, a coordinator can approve a valid match, stock is reserved exactly once, a volunteer can accept and complete an assignment, an expired offer can be replaced without reserving stock again, the third failure stops for coordinator intervention, and every attempt remains visible.