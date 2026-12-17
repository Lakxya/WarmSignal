# WarmSignal — System Architecture

**Status:** Approved for MVP implementation  
**Region:** AWS Asia Pacific (Mumbai), `ap-south-1`  
**Backend runtime:** Python 3.12  
**Infrastructure:** AWS SAM

## 1. Purpose

WarmSignal connects people and shelters requesting winter essentials with organisations that have available inventory and volunteers who can deliver those resources.

The platform must provide reliable request handling, inventory reservation, coordinator approval, volunteer assignment, expiry and reassignment, and an auditable delivery lifecycle.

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
A coordinator is an organisation member whose profile has `membershipRole = coordinator`.

In addition to organisation permissions, a coordinator can:
- Approve or reject proposed resource allocations for their organisation.
- Review failed volunteer assignment attempts.
- Manually select or reassign a volunteer after automated attempts are exhausted.
- Resolve dispatch exceptions.

Coordinator permission must be checked by the backend against the authenticated user's profile and organisation membership.

### Volunteer
- View assignment offers addressed to them.
- Accept or decline an offer.
- View their active deliveries.
- Update delivery progress.
- Mark a delivery as delivered, subject to server-side validation.

The backend must never trust a role, user ID, organisation ID, or permission supplied only in the request body.

## 4. Request and delivery lifecycles

Request lifecycle:

`OPEN → ALLOCATED → FULFILLED`

A request may also become `CANCELLED` if cancellation rules allow it.

Keep dispatch state separate from request state:

- `READY`
- `ASSIGNING`
- `NEEDS_COORDINATOR`
- `COMPLETED`

A request can remain `ALLOCATED` while dispatch is waiting for coordinator intervention. Its reserved stock must not be released merely because a volunteer assignment expires.

Delivery attempt lifecycle:

`PENDING_ACCEPTANCE → ACCEPTED → IN_TRANSIT → DELIVERED`

Other terminal states:

- `EXPIRED`
- `DECLINED`
- `CANCELLED`

`IN_TRANSIT` is optional for the first demo. A delivery can move from `ACCEPTED` directly to `DELIVERED` if the team does not implement the intermediate step.

Each assignment attempt is a separate record. Do not overwrite previous attempts.

## 5. Matching and allocation

The MVP matches requests and inventory using:

1. Region compatibility.
2. Item type compatibility.
3. Available quantity greater than or equal to the requested quantity.
4. Organisation eligibility.

The system proposes a match. An organisation coordinator must approve it before inventory is reserved.

For the MVP, one request is allocated from one inventory record.

### Atomic allocation

Allocation must use DynamoDB `TransactWriteItems` so that all changes succeed or fail together:

1. Confirm that the request is still `OPEN`.
2. Confirm that the inventory has sufficient available quantity.
3. Decrease `availableQty` and increase `reservedQty`.
4. Change the request to `ALLOCATED` and set dispatch state to `ASSIGNING`.
5. Create the first delivery attempt in `PENDING_ACCEPTANCE`.

Use conditional expressions to prevent duplicate allocation and overselling.

If any condition fails, the transaction must fail without partially updating the records.

## 6. Volunteer assignment and reassignment

Each attempt has a 15-minute acceptance window.

The MVP permits a maximum of three attempts per request before coordinator intervention.

An attempt counts when an offer is created. A volunteer decline or timeout consumes that attempt.

For automated assignment:
- Find an eligible volunteer in the relevant region.
- Exclude volunteers already attempted for this request.
- Ensure the volunteer has no conflicting active offer or assignment.
- Conditionally reserve that volunteer for the new offer.
- Create a new delivery attempt with a unique ID and `expiresAt`.
- Record the attempted volunteer and attempt number.

If a volunteer declines or the offer expires:
- Conditionally mark that attempt as `DECLINED` or `EXPIRED`.
- Release the volunteer's temporary assignment lock.
- Do not modify inventory quantities.
- If fewer than three attempts have been made, try another eligible volunteer.
- If no eligible volunteer can be found, or three attempts have been exhausted, set dispatch state to `NEEDS_COORDINATOR`.

The coordinator can then manually choose an eligible volunteer and create a further assignment attempt. Coordinator intervention is outside the automatic three-attempt limit and must be audited.

### Expiry worker

EventBridge invokes a Lambda worker periodically, preferably once per minute.

The worker:
1. Queries the pending-assignment expiry index for due offers.
2. Uses a conditional update to expire only offers that are still pending and due.
3. Releases the relevant volunteer lock.
4. Creates a reassignment attempt or flags coordinator intervention.
5. Records the outcome.

The expiry worker must be idempotent. Repeated execution must not expire or reassign the same attempt twice.

DynamoDB TTL is not used as a scheduler. TTL may be used later for cleanup of disposable records only.

## 7. Data storage

Use four on-demand DynamoDB tables:

- `Profiles`
- `Requests`
- `Inventory`
- `Deliveries`

Use stable IDs and ISO-8601 UTC timestamps. Store quantities as integers. Use conditional writes and transactions for critical state changes.

The detailed key schema and indexes are documented in `data-model.md`.

## 8. API and authentication

API Gateway HTTP API uses a JWT authorizer connected to Cognito.

Lambda handlers must additionally verify:
- The caller's role.
- Ownership of the requested resource.
- Organisation membership.
- Coordinator permission where required.
- Whether the requested state transition is valid.

The API must validate input types, lengths, enum values, quantities, region identifiers, and state transitions.

The frontend must never be given AWS credentials.

## 9. Notifications

Use SNS for operational email alerts to confirmed email subscriptions.

SNS email subscriptions require recipient confirmation. The MVP should use confirmed organisation/coordinator and operational subscriptions, with notification messages containing minimal information and an authenticated application link.

Do not assume that publishing to a shared SNS topic sends a private email to an arbitrary individual. If private, per-user transactional email becomes necessary, evaluate Amazon SES as a separate enhancement.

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

The MVP is complete when a requester can submit a request, an organisation can add inventory, a coordinator can approve a valid match, stock is reserved exactly once, a volunteer can accept and complete an assignment, expired offers can be reassigned without double-reserving stock, and the full lifecycle is visible in an audit trail.