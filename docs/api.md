# WarmSignal — API Contract

**Status:** Approved for MVP implementation  
**Base URL:** the HTTP API invoke URL for stack `warmsignal-dev` in `ap-south-1`  
**Auth:** `Authorization: Bearer <Cognito ID token>` on every route except `GET /health`

JSON field names are camelCase. Timestamps are UTC `YYYY-MM-DDTHH:MM:SSZ`. Quantities are integers. The API never returns AWS credentials, raw DynamoDB condition strings, or tokens.

Related detail: state and conditions in `data-model.md`, roles in `architecture.md`.

## 1. Common behaviour

### Headers

| Header | Where |
|---|---|
| `Authorization` | All routes except health |
| `Idempotency-Key` | `POST /requests` and `POST /requests/{requestId}/allocation`. UUID. Required. |
| `Content-Type: application/json` | Requests with a body |

### Error body

```json
{ "error": "CONFLICT", "message": "Request is no longer open." }
```

| HTTP | `error` | When |
|---|---|---|
| 400 | `VALIDATION_ERROR` | Body, path, or header fails validation |
| 401 | `UNAUTHENTICATED` | Missing or invalid ID token |
| 403 | `FORBIDDEN` | Caller can see the resource and lacks the role or coordinator permission |
| 404 | `NOT_FOUND` | Missing id, or the caller must not learn that another organisation's row exists |
| 409 | `REQUEST_NOT_OPEN` | Approval raced with another update |
| 409 | `INSUFFICIENT_STOCK` | `availableQty` is below the request quantity |
| 409 | `PROPOSAL_MISMATCH` | Stored proposal no longer matches the row the handler loaded |
| 409 | `ATTEMPT_LIMIT` | A fourth attempt was requested |
| 409 | `VOLUNTEER_UNAVAILABLE` | Volunteer failed the availability condition |
| 409 | `ASSIGNMENT_EXPIRED` | Accept at or after `expiresAt` |
| 409 | `ILLEGAL_TRANSITION` | Status pair is not in the state tables |
| 409 | `CONFLICT` | Other conditional-write failure, including a different idempotency key after success |

A repeated call that already achieved the same result returns `200` and the current resource. Examples: the same allocation key, accept after accept, deliver after deliver.

List responses:

```json
{ "items": [], "nextToken": null }
```

`limit` defaults to 20 and cannot exceed 50. `nextToken` is an opaque string.

### Validation used by several routes

| Field | Rule |
|---|---|
| `region` | `^[A-Z][A-Z0-9]{1,31}$` |
| `itemType` | `BLANKETS`, `WARM_CLOTHING`, or `FOOD_PACKS` |
| `quantity` | Integer from 1 to 100 |
| `displayName` | 1 to 80 characters |
| `availableQtyDelta` | Non-zero integer from -1000 to 1000, and the resulting `availableQty` is >= 0 |
| `volunteerId` | 1 to 128 characters |

These numeric caps are implementation bounds. Changing them does not change the workflow.

### Authorisation helper

Every protected handler:

1. Reads `sub` and `cognito:groups` from the authorizer.
2. Loads `Profiles` by `sub`.
3. Requires exactly one of `Requester`, `Organisation`, or `Volunteer`, mapped to `REQUESTER`, `ORGANISATION`, or `VOLUNTEER`.
4. Requires `profile.role` to match that group.
5. Uses `profile.organisationId` and `profile.membershipRole` for organisation checks. Those values in a body are ignored.

## 2. Health

### `GET /health`

No authentication.

**200**

```json
{ "status": "ok" }
```

## 3. Profiles

### `GET /profiles/me`

Any authenticated role. Creates the profile on first call:

- `userId` comes from Cognito `sub`.
- `role` is derived from the single valid Cognito group (`Requester` → `REQUESTER`, `Organisation` → `ORGANISATION`, `Volunteer` → `VOLUNTEER`).
- `displayName` resolution order:
  1. Prefer the trimmed Cognito `name` attribute when it is 1–80 characters.
  2. Otherwise, use the trimmed email prefix (the part before `@`) when it is 1–80 characters.
  3. If neither candidate is valid, return **400 `VALIDATION_ERROR`** and do not create the profile. Do not silently truncate names or invent another fallback.
- `region` is initially unset (`null`). No default region is invented.
- Organisation bootstrap: generates a new `organisationId` and sets `membershipRole = coordinator`.
- Requester and volunteer profiles omit organisation fields. Volunteers start `availability = AVAILABLE`, and `ProfilesVolunteerIndex` attributes (`volunteerPk`, `volunteerSk`) are omitted while `region` is unset (never written with `None`, `null`, or any placeholder).

**200**

```json
{
  "userId": "COGNITO_SUB",
  "role": "ORGANISATION",
  "membershipRole": "coordinator",
  "organisationId": "ORG_123",
  "displayName": "Demo Organisation",
  "region": null,
  "availability": null
}
```

### `PUT /profiles/me`

Any authenticated role. Body:

```json
{ "displayName": "Demo Organisation", "region": "BHOPAL", "availability": "UNAVAILABLE" }
```

`displayName` and `region` may be sent by any role. A user must set `region` through `PUT /profiles/me` before a Requester can submit a request (`POST /requests`), an Organisation can publish inventory (`POST /inventory`), or a Volunteer can accept an offer (`POST /deliveries/{deliveryId}/accept`); calling those routes without a profile `region` returns **400 `VALIDATION_ERROR`** (`"Set your region in your profile before performing this action."`). When a volunteer saves a valid `region` through `PUT /profiles/me`, `volunteerPk` and `volunteerSk` are populated according to `docs/data-model.md`. `availability` may be `AVAILABLE` or `UNAVAILABLE` and only for volunteers, and only when `currentAssignmentId` is empty. Other profile fields in the body do not change stored values.

**200** returns the profile. **409 `ILLEGAL_TRANSITION`** when a locked volunteer tries to change availability.

## 4. Requests

### `POST /requests`

**Role:** `REQUESTER`.

**Profile prerequisite:** The caller's profile must have a valid `region` set via `PUT /profiles/me`; otherwise returns **400 `VALIDATION_ERROR`** with message `"Set your region in your profile before performing this action."`.

**Headers:** `Idempotency-Key` UUID, stored as `requestId`.

```json
{ "region": "BHOPAL", "itemType": "BLANKETS", "quantity": 20 }
```

The handler writes an `OPEN` request with dispatch `READY`, then runs matching. A candidate sets `matchStatus = PENDING` and the proposal ids. No candidate sets `matchStatus = UNMATCHED`. Neither result changes inventory.

**201** (or **200** when the key already exists)

```json
{
  "requestId": "6f1c0c3e-2b1a-4e0a-9a1c-0d5e6f708192",
  "status": "OPEN",
  "dispatchStatus": "READY",
  "region": "BHOPAL",
  "itemType": "BLANKETS",
  "quantity": 20,
  "matchStatus": "PENDING",
  "proposedOrganisationId": "ORG_123"
}
```

The response omits internal index attribute names.

### `GET /requests/mine`

**Role:** `REQUESTER`. Paginated list of the caller's requests, newest first.

### `GET /requests/{requestId}`

Allowed for the requester who owns it, an organisation member of `proposedOrganisationId` or `allocatedOrganisationId`, or a volunteer with a delivery for this request. Anyone else receives **404**.

### `POST /requests/{requestId}/cancel`

**Role:** owning requester. Allowed only while `status = OPEN`.

**200** returns the cancelled request. **409 `ILLEGAL_TRANSITION`** otherwise.

### `POST /requests/{requestId}/match`

**Role:** owning requester. Allowed only while `status = OPEN` and `matchStatus = UNMATCHED`. Runs the matcher again and returns the request. Existing `rejectedInventoryIds` still apply.

### `POST /requests/{requestId}/proposal/reject`

**Role:** coordinator of `proposedOrganisationId`.

No body. Appends the current `proposedInventoryId` to `rejectedInventoryIds` (maximum 10) and runs the matcher again. Inventory quantities stay unchanged.

**200** returns the request, either with a new proposal or `matchStatus = UNMATCHED`.

**404** when the caller is not in that organisation. **403** when they are a member without coordinator permission.

## 5. Inventory

### `POST /inventory`

**Role:** `ORGANISATION`, and the new row's `organisationId` is the caller's.

**Profile prerequisite:** The caller's profile must have a valid `region` set via `PUT /profiles/me`; otherwise returns **400 `VALIDATION_ERROR`** with message `"Set your region in your profile before performing this action."`.

```json
{ "region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 100 }
```

**201**

```json
{
  "inventoryId": "INV_UUID",
  "organisationId": "ORG_123",
  "region": "BHOPAL",
  "itemType": "BLANKETS",
  "availableQty": 100,
  "reservedQty": 0
}
```

### `GET /organisations/me/inventory`

**Role:** `ORGANISATION`. Paginated rows for the caller's `organisationId`.

### `GET /inventory/{inventoryId}`

**Role:** `ORGANISATION` member of that row. **404** for every other caller.

### `PATCH /inventory/{inventoryId}`

**Role:** same organisation.

```json
{ "availableQtyDelta": 10 }
```

Does not change `reservedQty`, `itemType`, `region`, or `organisationId`.

**200** returns the inventory row. **400** when the delta is illegal. **409 `CONFLICT`** when the conditional update loses to a concurrent allocation.

## 6. Allocation

### `GET /organisations/me/proposals`

**Role:** `ORGANISATION`. Paginated open proposals for the caller's organisation. Members may read. Approval is a different route.

### `POST /requests/{requestId}/allocation`

**Role:** coordinator of `proposedOrganisationId`.

**Headers:** `Idempotency-Key`.

Empty body. The inventory id comes from the stored proposal.

On success the handler commits the allocation transaction, then calls assignment. The HTTP response includes both results when assignment also finishes:

```json
{
  "request": {
    "requestId": "REQ_UUID",
    "status": "ALLOCATED",
    "dispatchStatus": "ASSIGNING",
    "allocatedOrganisationId": "ORG_123",
    "allocatedQuantity": 20
  },
  "assignment": {
    "deliveryId": "DELIVERY_UUID",
    "status": "PENDING_ACCEPTANCE",
    "attemptNumber": 1,
    "expiresAt": "2026-12-17T10:15:00Z"
  }
}
```

When the reservation commits and no volunteer is available, `assignment` is `null`, `dispatchStatus` is `NEEDS_COORDINATOR`, and `assignmentBlockReason` is `NO_ELIGIBLE_VOLUNTEER`. The reservation remains.

**200** for an idempotent replay of the same key: the stored request, plus the existing delivery when `activeDeliveryId` is set. The replay does not run the allocation transaction again and does not create another attempt. A missing attempt after a committed reservation is resumed by the expiry worker, not by calling this route again. **409** using the codes in section 1 when a condition fails. A failed transaction leaves the previous quantities in place.

## 7. Deliveries and assignment

### `GET /organisations/me/dispatch`

**Role:** `ORGANISATION`. Query `dispatchStatus` optional: `ASSIGNING`, `NEEDS_COORDINATOR`, `COMPLETED`, or `CANCELLED`. Paginated allocated requests for the caller's organisation.

### `GET /requests/{requestId}/attempts`

Callers who may `GET` the request. Returns every attempt in order. This is the audit trail.

```json
{
  "items": [
    {
      "deliveryId": "DELIVERY_UUID",
      "attemptNumber": 1,
      "volunteerId": "VOLUNTEER_SUB",
      "status": "EXPIRED",
      "expiresAt": "2026-12-17T10:15:00Z"
    }
  ]
}
```

### `GET /volunteers/me/assignments`

**Role:** `VOLUNTEER`. Paginated deliveries for the caller.

### `GET /deliveries/{deliveryId}`

The assigned volunteer, or an organisation member of the delivery's `organisationId`, or the owning requester. Others receive **404**.

### `POST /deliveries/{deliveryId}/accept`

**Role:** the assigned volunteer.

**Profile prerequisite:** The caller's profile must have a valid `region` set via `PUT /profiles/me`; otherwise returns **400 `VALIDATION_ERROR`** with message `"Set your region in your profile before performing this action."`.

No body. Succeeds only from `PENDING_ACCEPTANCE` while `expiresAt > now`.

**200**

```json
{ "deliveryId": "DELIVERY_UUID", "status": "ACCEPTED", "attemptNumber": 1 }
```

**409 `ASSIGNMENT_EXPIRED`** at or after `expiresAt`. **409 `ILLEGAL_TRANSITION`** when the row is already expired or declined. A second accept by the same volunteer after success returns **200**.

### `POST /deliveries/{deliveryId}/decline`

**Role:** the assigned volunteer. From `PENDING_ACCEPTANCE` only. Inventory is unchanged. The service then creates the next attempt or sets coordinator intervention, and the response includes the request's new `dispatchStatus` and `attemptCount`.

### `POST /deliveries/{deliveryId}/start`

**Role:** the assigned volunteer. `ACCEPTED` → `IN_TRANSIT`. Optional for the demo UI.

### `POST /deliveries/{deliveryId}/deliver`

**Role:** the assigned volunteer, or a coordinator of the delivery's organisation.

From `ACCEPTED` or `IN_TRANSIT`. Completes the full `allocatedQuantity`, sets the request to `FULFILLED`, and decreases `reservedQty` once.

**200** returns the delivery and the request status.

### `POST /requests/{requestId}/assignments`

**Role:** coordinator of `allocatedOrganisationId`.

```json
{ "volunteerId": "VOLUNTEER_SUB" }
```

Allowed only when `attemptCount < 3` and `assignmentBlockReason = NO_ELIGIBLE_VOLUNTEER`. The named volunteer must be eligible. This creates the next ordinary attempt, with a 15-minute `expiresAt`, and counts toward the three attempts.

**409 `ATTEMPT_LIMIT`** when three attempts already exist. **409 `VOLUNTEER_UNAVAILABLE`** when the condition fails. **404** for another organisation.

### `POST /requests/{requestId}/allocation/release`

**Role:** coordinator of `allocatedOrganisationId`.

No body. Allowed when the active delivery is absent, `PENDING_ACCEPTANCE`, `EXPIRED`, or `DECLINED`. Pending attempts become `CANCELLED`. Reserved quantity returns to available quantity. The request becomes `CANCELLED`.

**409 `ILLEGAL_TRANSITION`** when the active delivery is `ACCEPTED`, `IN_TRANSIT`, or `DELIVERED`.

## 8. What is not an endpoint

- The expiry worker is EventBridge → Lambda, not an HTTP route.
- Clients cannot PATCH a status field.
- Clients cannot choose `expiresAt`, `attemptCount`, or inventory ids at approval time.
- There is no SMS endpoint and no per-user email subscription endpoint. Operational mail is the shared SNS topic described in `architecture.md`.
