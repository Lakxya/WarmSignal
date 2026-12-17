# WarmSignal — DynamoDB Data Model

**Status:** Approved MVP schema  
**Region:** `ap-south-1`

## 1. Design principles

- Use four DynamoDB tables.
- Use UUIDs for application-generated entity IDs.
- Use Cognito `sub` as the authenticated user identifier.
- Store timestamps in UTC ISO-8601 format.
- Store quantities as integers.
- Keep request allocation separate from volunteer assignment.
- Preserve every delivery attempt for auditing.
- Use transactions and conditional expressions for critical operations.

The MVP supports one item type and one inventory source per request.

## 2. Profiles table

**Primary key:** `userId` (partition key)

Example:

```json
{
  "userId": "COGNITO_SUB",
  "role": "ORGANISATION",
  "membershipRole": "coordinator",
  "organisationId": "ORG_123",
  "displayName": "Demo Organisation",
  "region": "BHOPAL",
  "availability": "AVAILABLE",
  "currentAssignmentId": null,
  "createdAt": "2026-12-17T10:00:00Z",
  "updatedAt": "2026-12-17T10:00:00Z"
}
```

For a volunteer, `availability` can be:
- `AVAILABLE`
- `OFFERED`
- `ASSIGNED`
- `UNAVAILABLE`

For non-volunteers, availability fields are not required.

Suggested GSI:

- `GSI1PK`: `REGION#<region>#ROLE#VOLUNTEER`
- `GSI1SK`: `AVAILABILITY#<availability>#<userId>`

This index supports finding volunteers in a region with a particular availability.

Only the backend may change roles, organisation membership, coordinator permission, or assignment-lock fields.

## 3. Requests table

**Primary key:** `requestId` (partition key)

Example:

```json
{
  "requestId": "REQ_UUID",
  "requesterId": "COGNITO_SUB",
  "region": "BHOPAL",
  "itemType": "BLANKETS",
  "quantity": 20,
  "status": "OPEN",
  "dispatchStatus": "READY",
  "allocatedInventoryId": null,
  "allocatedOrganisationId": null,
  "attemptCount": 0,
  "attemptedVolunteerIds": [],
  "createdAt": "2026-12-17T10:00:00Z",
  "updatedAt": "2026-12-17T10:00:00Z"
}
```

Allowed item types for MVP:
- `BLANKETS`
- `WARM_CLOTHING`
- `FOOD_PACKS`

Request statuses:
- `OPEN`
- `ALLOCATED`
- `FULFILLED`
- `CANCELLED`

Dispatch statuses:
- `READY`
- `ASSIGNING`
- `NEEDS_COORDINATOR`
- `COMPLETED`

Suggested GSIs:

**GSI1 — Region and request status**
- `GSI1PK`: `REGION#<region>#STATUS#<status>`
- `GSI1SK`: `<createdAt>#<requestId>`

**GSI2 — Requester history**
- `GSI2PK`: `REQUESTER#<requesterId>`
- `GSI2SK`: `<createdAt>#<requestId>`

`attemptCount` and `attemptedVolunteerIds` support the automatic reassignment limit. The backend must validate that a volunteer has not already been attempted before creating another offer.

## 4. Inventory table

**Primary key:** `inventoryId` (partition key)

Example:

```json
{
  "inventoryId": "INV_UUID",
  "organisationId": "ORG_123",
  "region": "BHOPAL",
  "itemType": "BLANKETS",
  "availableQty": 100,
  "reservedQty": 0,
  "createdAt": "2026-12-17T10:00:00Z",
  "updatedAt": "2026-12-17T10:00:00Z"
}
```

Suggested GSI:

- `GSI1PK`: `REGION#<region>#ITEM#<itemType>`
- `GSI1SK`: `ORG#<organisationId>#INVENTORY#<inventoryId>`

Rules:
- `availableQty` cannot become negative.
- `reservedQty` cannot become negative.
- Only authorised organisation members can manage their organisation's inventory.
- Allocation decreases available quantity and increases reserved quantity atomically.
- Reassignment does not modify either quantity.
- Delivery completion decreases reserved quantity.
- Cancellation/release rules must be implemented as an explicit, authorised transaction.

## 5. Deliveries table

**Primary key:** `deliveryId` (partition key)

Each offer is a separate delivery attempt.

Example:

```json
{
  "deliveryId": "DELIVERY_UUID",
  "requestId": "REQ_UUID",
  "inventoryId": "INV_UUID",
  "organisationId": "ORG_123",
  "volunteerId": "VOLUNTEER_COGNITO_SUB",
  "attemptNumber": 1,
  "status": "PENDING_ACCEPTANCE",
  "expiresAt": "2026-12-17T10:15:00Z",
  "createdAt": "2026-12-17T10:00:00Z",
  "updatedAt": "2026-12-17T10:00:00Z"
}
```

Suggested GSIs:

**GSI1 — Pending assignment expiry**
- `GSI1PK`: `STATUS#PENDING_ACCEPTANCE`
- `GSI1SK`: `<expiresAt>#<deliveryId>`

Only pending offers should have these GSI attributes. Remove them when the offer becomes terminal or is accepted.

**GSI2 — Volunteer delivery history**
- `GSI2PK`: `VOLUNTEER#<volunteerId>`
- `GSI2SK`: `<createdAt>#<deliveryId>`

**GSI3 — Request attempt history**
- `GSI3PK`: `REQUEST#<requestId>`
- `GSI3SK`: `ATTEMPT#<zero-padded-attemptNumber>`

Delivery statuses:
- `PENDING_ACCEPTANCE`
- `ACCEPTED`
- `IN_TRANSIT`
- `DELIVERED`
- `EXPIRED`
- `DECLINED`
- `CANCELLED`

## 6. Critical transaction patterns

### A. Coordinator approves allocation

Use `TransactWriteItems`:

1. Condition-check request: `status = OPEN`.
2. Update inventory: require `availableQty >= requested quantity`.
3. Decrease `availableQty`; increase `reservedQty`.
4. Update request to `ALLOCATED`, set dispatch state to `ASSIGNING`, record allocated inventory and organisation.
5. Create delivery attempt 1 with `PENDING_ACCEPTANCE` and an expiry timestamp.

All operations must succeed or none must take effect.

### B. Create an assignment attempt

Use a transaction:

1. Confirm request is allocated and dispatch is `ASSIGNING`.
2. Confirm the request has fewer than three automatic attempts.
3. Confirm the volunteer has not already been attempted for this request.
4. Conditionally change volunteer availability from `AVAILABLE` to `OFFERED`.
5. Set the volunteer's `currentAssignmentId`.
6. Increment request `attemptCount` and append volunteer ID to the attempted list.
7. Create a new pending delivery record.

If any condition fails, retry candidate selection or flag coordinator intervention. Do not create duplicate offers.

### C. Volunteer accepts

Use a transaction:

1. Confirm delivery is `PENDING_ACCEPTANCE`.
2. Confirm the authenticated caller is the assigned volunteer.
3. Confirm the offer has not expired.
4. Change delivery to `ACCEPTED` and remove pending-expiry index attributes.
5. Change volunteer availability from `OFFERED` to `ASSIGNED`.

### D. Volunteer declines or offer expires

Use a transaction:

1. Confirm the delivery is still pending.
2. Confirm the caller is authorised, or the worker is processing a due expiry.
3. Change delivery to `DECLINED` or `EXPIRED`.
4. Remove pending-expiry index attributes.
5. Release the volunteer lock only if `currentAssignmentId` still matches this delivery.
6. Keep inventory reservation unchanged.

Then create the next attempt if the automatic attempt limit has not been reached.

### E. Delivery completes

Use a transaction:

1. Confirm delivery is `ACCEPTED` or `IN_TRANSIT`.
2. Confirm the caller is the assigned volunteer or an authorised coordinator.
3. Change delivery to `DELIVERED`.
4. Release the volunteer assignment lock.
5. Decrease inventory `reservedQty` by the delivered quantity.
6. If this fulfils the request, set request status to `FULFILLED` and dispatch state to `COMPLETED`.

## 7. Idempotency and concurrency

- Generate a unique operation ID for allocation and other retriable critical operations.
- Use conditional writes to prevent duplicate transitions.
- Make the API return a stable result when the same idempotency key is retried.
- Use a dedicated idempotency table only if the team needs durable request-key records beyond the attributes and conditional writes in the four core tables.
- Do not rely on a prior read as proof that a later write is safe.
- DynamoDB GSIs are eventually consistent. Use conditional writes against base-table items for correctness.

## 8. Important implementation notes

- DynamoDB transactions support atomic writes across the four tables in the same AWS account and Region.
- Keep transaction sizes within DynamoDB limits.
- Avoid large unbounded lists in `attemptedVolunteerIds`; the MVP limit is small, but use a separate attempt-history query if the limit is expanded.
- Define request cancellation and reservation-release behaviour before implementing cancellation.
- Do not use DynamoDB TTL to trigger assignment expiry.
- Use UTC timestamps consistently and compare expiry timestamps server-side.