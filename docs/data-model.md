# WarmSignal — DynamoDB Data Model

**Status:** Approved MVP schema  
**Region:** `ap-south-1`  
**Physical table names:** `WarmSignal-dev-Profiles`, `WarmSignal-dev-Requests`, `WarmSignal-dev-Inventory`, `WarmSignal-dev-Deliveries`

## 1. Design principles

- Use four DynamoDB tables.
- Use UUIDs for application-generated entity IDs.
- Use Cognito `sub` as the authenticated user identifier.
- Store timestamps in UTC ISO-8601 format.
- Store quantities as integers.
- Keep request allocation separate from volunteer assignment.
- Preserve every delivery attempt for auditing.
- Use transactions and conditional expressions for critical operations.
- Compare timestamps as UTC strings with second precision: `YYYY-MM-DDTHH:MM:SSZ`. That form sorts correctly in a DynamoDB string key.
- Treat GSI reads as hints. Correctness comes from conditions on the base tables.

The MVP supports one item type and one inventory source per request. A request has one allocation, stored on the request row. Delivery attempts are the one-to-many side.

Lambda environment variables: `PROFILES_TABLE`, `REQUESTS_TABLE`, `INVENTORY_TABLE`, `DELIVERIES_TABLE`, `SNS_TOPIC_ARN`, `ASSIGNMENT_ACCEPT_MINUTES` (`15`), `MAX_ASSIGNMENT_ATTEMPTS` (`3`).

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
  "version": 1,
  "createdAt": "2026-12-17T10:00:00Z",
  "updatedAt": "2026-12-17T10:00:00Z"
}
```

`version` is an internal numeric optimistic-concurrency attribute initialized to `1` on bootstrap, conditioned and incremented on every profile write so stale updates fail with `409 CONFLICT`, and excluded from public API responses. Legacy records without a `version` attribute are treated as version `0` on read and migrated to version `1` on their first successful conditional save (`attribute_not_exists(#version)`).

For a volunteer, `availability` can be:
- `AVAILABLE`
- `OFFERED`
- `ASSIGNED`
- `UNAVAILABLE`

For non-volunteers, availability fields are not required.

Indexes:

**ProfilesVolunteerIndex** — sparse, present only when `role = VOLUNTEER`.
- `volunteerPk`: `REGION#<region>#ROLE#VOLUNTEER`
- `volunteerSk`: `AVAILABILITY#<availability>#<userId>`

Used to find volunteers in a region with a given availability. Any write that changes `availability` also rewrites `volunteerSk`, because that sort key contains the availability value.

**ProfilesOrganisationIndex** — sparse, present only when `organisationId` is set.
- `organisationPk`: `ORG#<organisationId>`
- `organisationSk`: `<userId>`

Used to list members of one organisation and to confirm that an organisation id belongs to an organisation profile.

Only the backend may change roles, organisation membership, coordinator permission, or assignment-lock fields. The first `ORGANISATION` profile created for a new organisation id is stored with `membershipRole = coordinator`. The value `member` is reserved and is not issued in the MVP. Inviting further members of the same organisation is unresolved and has no API.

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
  "allocatedQuantity": null,
  "proposedInventoryId": "INV_UUID",
  "proposedOrganisationId": "ORG_123",
  "matchStatus": "PENDING",
  "rejectedInventoryIds": [],
  "attemptCount": 0,
  "attemptedVolunteerIds": [],
  "activeDeliveryId": null,
  "assignmentBlockReason": null,
  "allocationIdempotencyKey": null,
  "lastNotifiedEventKey": null,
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
- `CANCELLED`

`matchStatus` is `PENDING`, `UNMATCHED`, or `APPROVED`. `assignmentBlockReason` is null, `NO_ELIGIBLE_VOLUNTEER`, or `ATTEMPT_LIMIT`.

`quantity` does not change after the row is created. `POST /requests` requires an `Idempotency-Key` UUID, and that UUID is the `requestId`. A retry of the same key returns the same row.

Indexes:

**RequestsByRequester**
- `requesterPk`: `REQUESTER#<requesterId>`
- `requesterSk`: `<createdAt>#<requestId>`

Lists one requester's requests. This is the caller history access pattern.

**RequestsByProposalOrg** — sparse, only while `status = OPEN` and `proposedOrganisationId` is set.
- `proposalPk`: `PROPOSAL#<proposedOrganisationId>`
- `proposalSk`: `<createdAt>#<requestId>`

Lists the organisation's queue of proposals waiting for a coordinator. Attributes are removed when the request leaves `OPEN`.

**RequestsByAllocatedOrg** — sparse, only after `allocatedOrganisationId` is set.
- `allocatedOrgPk`: `ORG#<allocatedOrganisationId>`
- `allocatedOrgSk`: `DISPATCH#<dispatchStatus>#<updatedAt>#<requestId>`

Lists that organisation's allocated work, including rows that need a coordinator.

**RequestsByDispatch** — sparse, attributes exist only while `dispatchStatus = ASSIGNING`.
- `dispatchPk`: `DISPATCH#ASSIGNING`
- `dispatchSk`: `<updatedAt>#<requestId>`

Lets the worker resume allocation rows whose assignment step did not finish. The partition is only the in-progress set, which is what the worker needs. A region-status index is omitted because matching reads the inventory index, and the coordinator queue reads `RequestsByProposalOrg`.

`attemptCount` and `attemptedVolunteerIds` enforce the three-attempt cap. `activeDeliveryId` is the single active-attempt lock. It stays pointed at an expired or declined attempt until the replacement transaction changes it. `rejectedInventoryIds` is capped at 10 ids.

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

Indexes:

**InventoryByRegionItem**
- `regionItemPk`: `REGION#<region>#ITEM#<itemType>`
- `regionItemSk`: `INV#<inventoryId>`

The matcher queries this partition and filters `availableQty` in Lambda. A region plus item type is expected to stay small for the hackathon. The sort key does not rank quantity.

**InventoryByOrganisation**
- `orgInventoryPk`: `ORG#<organisationId>`
- `orgInventorySk`: `ITEM#<itemType>#INV#<inventoryId>`

Lists one organisation's stock for its dashboard.

`itemType`, `region`, and `organisationId` are immutable after create. Callers send `availableQtyDelta` to restock or shrink unreserved stock. They cannot write `reservedQty` directly.

Rules:
- `availableQty` cannot become negative.
- `reservedQty` cannot become negative.
- Only authorised organisation members can manage their organisation's inventory.
- Allocation decreases available quantity and increases reserved quantity atomically.
- Reassignment does not modify either quantity.
- Delivery completion decreases reserved quantity by the allocated quantity.
- Requester cancellation is allowed only while `status = OPEN`. It changes the request to `CANCELLED` and removes proposal index attributes. It does not write inventory.
- Coordinator release is allowed while the request is `ALLOCATED`, the caller is a coordinator of `allocatedOrganisationId`, and the active delivery is absent, `PENDING_ACCEPTANCE`, `EXPIRED`, or `DECLINED`. A pending attempt becomes `CANCELLED` and its volunteer lock is released. `ACCEPTED`, `IN_TRANSIT`, and `DELIVERED` block release. The transaction moves `reservedQty` back to `availableQty` and sets the request to `CANCELLED` with dispatch `CANCELLED`.
- `FULFILLED` requests cannot be cancelled.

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
  "quantity": 20,
  "region": "BHOPAL",
  "itemType": "BLANKETS",
  "expiresAt": "2026-12-17T10:15:00Z",
  "createdAt": "2026-12-17T10:00:00Z",
  "updatedAt": "2026-12-17T10:00:00Z",
  "expiryPk": "STATUS#PENDING_ACCEPTANCE",
  "expirySk": "2026-12-17T10:15:00Z#DELIVERY_UUID"
}
```

Indexes:

**DeliveriesByExpiry** — sparse.
- `expiryPk`: `STATUS#PENDING_ACCEPTANCE`
- `expirySk`: `<expiresAt>#<deliveryId>`

The worker queries `expiryPk` and `expirySk <= <now>#\uffff`. Only `PENDING_ACCEPTANCE` rows carry these attributes. Accept, decline, expire, and cancel remove them.

**DeliveriesByVolunteer**
- `volunteerPk`: `VOLUNTEER#<volunteerId>`
- `volunteerSk`: `<createdAt>#<deliveryId>`

Lists the signed-in volunteer's attempts.

**DeliveriesByRequest**
- `requestPk`: `REQUEST#<requestId>`
- `requestSk`: `ATTEMPT#<zero-padded-attemptNumber>`

Returns the audit trail in attempt order. An organisation-wide delivery index is unnecessary because the coordinator starts from `RequestsByAllocatedOrg` and then reads attempts by `requestId`.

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

`TransactWriteItems` across the request and the inventory row:

1. Request condition: `status = OPEN` and `proposedInventoryId` equals the inventory id loaded from the request. The handler also checks that the caller's profile `organisationId` equals `proposedOrganisationId` and `membershipRole = coordinator` before calling DynamoDB.
2. Inventory condition: `availableQty >= quantity`, `region` and `itemType` match the request, and `organisationId` matches the proposal.
3. Decrease `availableQty`; increase `reservedQty`.
4. Set request `status = ALLOCATED`, `dispatchStatus = ASSIGNING`, `matchStatus = APPROVED`, `allocatedInventoryId`, `allocatedOrganisationId`, `allocatedQuantity`, and `allocationIdempotencyKey`. Set the allocated-org and dispatch index attributes. Remove the proposal index attributes.

The transaction does not put a delivery row and does not update a profile. Failure of either condition cancels both writes.

If the stored `allocationIdempotencyKey` already equals the caller's key, the handler returns the current request and, when `activeDeliveryId` is set, the existing delivery. It does not start another allocation transaction or another assignment transaction. A reservation whose assignment step never finished is resumed by the worker, not by replaying approval.

### B. Create an assignment attempt

A separate transaction from allocation. Inventory is not part of it. Two entry conditions share the rest of the transaction:

- Automatic entry: `dispatchStatus = ASSIGNING` and `assignmentBlockReason` is null. This is the handler immediately after allocation, the expiry worker, and recovery of an `ASSIGNING` row.
- Coordinator entry: `dispatchStatus = NEEDS_COORDINATOR` and `assignmentBlockReason = NO_ELIGIBLE_VOLUNTEER`. The same transaction sets dispatch back to `ASSIGNING`, clears `assignmentBlockReason`, and restores the dispatch-index attributes.

Shared conditions and writes:

1. Request condition: `status = ALLOCATED`, `attemptCount` equals the value read by the handler, `attemptCount < 3`, the volunteer id is not in `attemptedVolunteerIds`, and `activeDeliveryId` is absent or equals the expired or declined delivery being replaced. `ATTEMPT_LIMIT` never matches either entry.
2. Volunteer condition: `role = VOLUNTEER`, `region` matches the request, `availability = AVAILABLE`, and `currentAssignmentId` is absent.
3. Set the volunteer to `OFFERED`, set `currentAssignmentId` to the new delivery id, and rewrite `volunteerSk`.
4. Increment `attemptCount`, append the volunteer id, and set `activeDeliveryId` to the new delivery id.
5. Put the delivery with `attribute_not_exists(deliveryId)`, `status = PENDING_ACCEPTANCE`, `expiresAt = now + 15 minutes`, `attemptNumber = attemptCount + 1`, and the expiry-index attributes.

If the volunteer condition fails, the handler tries another candidate or sets `NEEDS_COORDINATOR` with `NO_ELIGIBLE_VOLUNTEER`. That flag update is its own conditional write (`assignmentBlockReason` still null, `attemptCount` unchanged) and removes the `ASSIGNING` index attributes so the worker stops polling the row. The coordinator route is then the only way to open the next attempt.

### C. Volunteer accepts

Use a transaction:

1. Delivery condition: `status = PENDING_ACCEPTANCE`, `volunteerId` is the caller's `sub`, and `expiresAt > now`. At `expiresAt == now` accept fails.
2. Set `ACCEPTED` and remove `expiryPk` and `expirySk`.
3. Volunteer condition: `currentAssignmentId` equals this delivery and `availability = OFFERED`. Set `availability = ASSIGNED` and rewrite `volunteerSk`.

A retry after a successful accept returns the accepted row. A concurrent expire loses if accept commits first, and accept loses if `expiresAt <= now` or the status is already `EXPIRED`.

### D. Volunteer declines or offer expires

Expire condition: `status = PENDING_ACCEPTANCE` and `expiresAt <= now`. Decline condition: `status = PENDING_ACCEPTANCE` and `volunteerId` is the caller. Decline is allowed before the deadline. Both updates remove the expiry-index attributes and do not change inventory.

Release the volunteer in a following conditional update: `currentAssignmentId` must still equal this delivery. If it does not, the lock is already gone and reassignment continues.

Leave `activeDeliveryId` on this delivery id until the next assignment transaction replaces it.

Then create the next attempt when `attemptCount < 3`. Otherwise set `assignmentBlockReason = ATTEMPT_LIMIT` and `dispatchStatus = NEEDS_COORDINATOR`, and remove the `ASSIGNING` dispatch-index attributes.

A second worker that loses the expire or decline condition does not write that delivery again. If the first worker recorded `EXPIRED` or `DECLINED` and stopped before creating the replacement, the `RequestsByDispatch` scan described in `architecture.md` creates that one replacement. The scan does not create a further attempt when `activeDeliveryId` already points at a `PENDING_ACCEPTANCE` row. Neither path updates inventory.

### E. Delivery completes

The MVP delivers the full `allocatedQuantity`. There is no partial completion.

Use a transaction:

1. Delivery condition: `status` is `ACCEPTED` or `IN_TRANSIT`, and the caller is `volunteerId` or a coordinator whose profile organisation matches `organisationId`.
2. Set the delivery to `DELIVERED`.
3. Volunteer condition: `currentAssignmentId` equals this delivery. Set `availability = AVAILABLE`, remove `currentAssignmentId`, and rewrite `volunteerSk`.
4. Inventory condition: `reservedQty >= allocatedQuantity`. Decrease `reservedQty` by that amount. Leave `availableQty` as it is. The goods have left stock.
5. Request condition: `status = ALLOCATED` and `activeDeliveryId` equals this delivery. Set `FULFILLED` and dispatch `COMPLETED`, and remove the `ASSIGNING` index attributes. Leave `activeDeliveryId` so the completed attempt stays discoverable.

A retry that finds the delivery already `DELIVERED` returns that row and does not change quantities again.

## 7. Idempotency and concurrency

- `POST /requests` uses the `Idempotency-Key` UUID as `requestId` and puts the row with `attribute_not_exists(requestId)`.
- Approval stores `allocationIdempotencyKey` on the request. The same key returns the stored allocation. A different key on an already allocated request is a conflict.
- Accept, decline, deliver, and cancel return the current row when the requested transition has already happened for that caller.
- A prior read is not proof that a later write is safe. Every critical write repeats the condition.
- DynamoDB GSIs are eventually consistent. Conditional writes hit the base tables.
- The four core tables hold the idempotency data. Add another table only if a later requirement cannot be expressed as a key or a conditional attribute.
- Map `TransactionCanceledException` reasons to the API error codes in `api.md`. Responses omit raw condition strings.

## 8. Important implementation notes

- DynamoDB transactions support atomic writes across these tables in the same AWS account and Region.
- Keep each transaction inside the 100-item DynamoDB limit. These transactions touch two or three items.
- `attemptedVolunteerIds` holds at most three ids. `rejectedInventoryIds` holds at most ten. Attempt history for display is `DeliveriesByRequest`.
- Cancellation and reservation release are specified in section 4.
- DynamoDB TTL is not the assignment scheduler.
- Use UTC timestamps and compare expiry on the server. Tests inject the clock. The dev stack keeps `ASSIGNMENT_ACCEPT_MINUTES` at 15.

## 9. State transitions

### Requests

| From | To | Who | Writes |
|---|---|---|---|
| — | `OPEN` | Requester | Create row, dispatch `READY`, proposal if a candidate exists |
| `OPEN` | `CANCELLED` | Requester | Dispatch `CANCELLED`, clear proposal index |
| `OPEN` | `ALLOCATED` | Coordinator of the proposed organisation | Reserve inventory, dispatch `ASSIGNING` |
| `ALLOCATED` | `FULFILLED` | Assigned volunteer, or coordinator of the allocated organisation, completing a delivery | Release `reservedQty`, dispatch `COMPLETED` |
| `ALLOCATED` | `CANCELLED` | Coordinator of the allocated organisation | Return reserved stock, cancel the open attempt, dispatch `CANCELLED` |

`FULFILLED` and `CANCELLED` have no further request transition.

### Dispatch

| From | To | When |
|---|---|---|
| `READY` | `ASSIGNING` | Allocation commits |
| `READY` | `CANCELLED` | Requester cancels an open request |
| `ASSIGNING` | `NEEDS_COORDINATOR` | No eligible volunteer, or the third attempt fails |
| `NEEDS_COORDINATOR` | `ASSIGNING` | Coordinator names a volunteer and `attemptCount < 3` |
| `ASSIGNING` | `COMPLETED` | Delivery is `DELIVERED` |
| `ASSIGNING` or `NEEDS_COORDINATOR` | `CANCELLED` | Coordinator releases the reservation while the active attempt is absent, pending, expired, or declined |

Accept and `IN_TRANSIT` leave dispatch at `ASSIGNING`. The delivery row stores that progress.

### Deliveries

| From | To | Who |
|---|---|---|
| — | `PENDING_ACCEPTANCE` | Assignment transaction |
| `PENDING_ACCEPTANCE` | `ACCEPTED` | Assigned volunteer, and `expiresAt > now` |
| `ACCEPTED` | `IN_TRANSIT` | Assigned volunteer |
| `ACCEPTED` or `IN_TRANSIT` | `DELIVERED` | Assigned volunteer, or the organisation coordinator |
| `PENDING_ACCEPTANCE` | `DECLINED` | Assigned volunteer |
| `PENDING_ACCEPTANCE` | `EXPIRED` | Expiry worker, and `expiresAt <= now` |
| `PENDING_ACCEPTANCE` | `CANCELLED` | Coordinator release |

Any other pair is rejected. The frontend cannot post a raw status.

### Inventory quantities

| Event | `availableQty` | `reservedQty` |
|---|---|---|
| Create or positive restock | Increases | Unchanged |
| Shrink stock | Decreases only when the result stays at least 0; otherwise the write is rejected | Unchanged |
| Allocation | Decreases by the request quantity | Increases by the same quantity |
| Reassignment, accept, decline, expire | Unchanged | Unchanged |
| Deliver | Unchanged | Decreases by `allocatedQuantity` |
| Coordinator release | Increases by `allocatedQuantity` | Decreases by `allocatedQuantity` |

### Volunteer availability

| From | To | When |
|---|---|---|
| `AVAILABLE` | `OFFERED` | Attempt created |
| `OFFERED` | `ASSIGNED` | Accept commits |
| `OFFERED` | `AVAILABLE` | Decline, expire, or cancel releases the lock |
| `ASSIGNED` | `AVAILABLE` | Delivery completes |
| `AVAILABLE` | `UNAVAILABLE` | The volunteer updates their own profile |
| `UNAVAILABLE` | `AVAILABLE` | The volunteer updates their own profile, and `currentAssignmentId` is empty |

## 10. Access patterns

| Need | Read |
|---|---|
| Signed-in profile | Profiles base, key `userId = sub` |
| Volunteers available in a region | `ProfilesVolunteerIndex` |
| Members of an organisation | `ProfilesOrganisationIndex` |
| One request | Requests base |
| My requests | `RequestsByRequester` |
| Proposals waiting on my organisation | `RequestsByProposalOrg` |
| My organisation's allocated requests | `RequestsByAllocatedOrg` |
| Assignment recovery scan | `RequestsByDispatch` |
| One inventory row | Inventory base |
| Match candidates | `InventoryByRegionItem`, then filter quantity |
| My organisation's stock | `InventoryByOrganisation` |
| Due offers | `DeliveriesByExpiry` |
| My assignments | `DeliveriesByVolunteer` |
| Attempt audit | `DeliveriesByRequest` |