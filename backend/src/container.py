"""Application dependency container and FastAPI auth dependencies."""

from __future__ import annotations

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.common.auth import AUTH_MODE_AWS, authenticate_request, resolve_auth_mode
from src.models import Profile
from src.repositories.deliveries_repo import InMemoryDeliveriesRepository
from src.repositories.inventory_repo import InMemoryInventoryRepository
from src.repositories.profiles_repo import (
    DynamoDBProfilesRepository,
    InMemoryProfilesRepository,
    ProfilesRepository,
)
from src.repositories.requests_repo import InMemoryRequestsRepository
from src.repositories.transactions import (
    InMemoryDataStore,
    InMemoryTransactionManager,
    NoOpTransactionManager,
    TransactionManager,
)
from src.services.allocation import AllocationService
from src.services.assignment import AssignmentService
from src.services.expiry import ExpiryService
from src.services.inventory import InventoryService
from src.services.matching import MatchingService
from src.services.notifications import NotificationService
from src.services.profiles import ProfileService
from src.services.requests import RequestService

_bearer_scheme = HTTPBearer(
    auto_error=False,
    description=(
        "Local development Bearer token. Example: `dev:req-1:Requester`, "
        "`dev:org-1:Organisation`, or `dev:vol-1:Volunteer`."
    ),
)


class AppContainer:
    """Wires repositories, transactions, and domain services for a backend instance."""

    def __init__(self, *, auth_mode: str | None = None) -> None:
        self.auth_mode = resolve_auth_mode(auth_mode)
        self.store = InMemoryDataStore()
        self.tx = InMemoryTransactionManager(self.store)

        self.profiles_repo = InMemoryProfilesRepository(self.store)
        self.requests_repo = InMemoryRequestsRepository(self.store)
        self.inventory_repo = InMemoryInventoryRepository(self.store)
        self.deliveries_repo = InMemoryDeliveriesRepository(self.store)

        self.notifications = NotificationService(self.requests_repo, self.tx)
        self.matching = MatchingService(self.inventory_repo)
        self.profiles = ProfileService(self.profiles_repo, self.tx)
        self.inventory = InventoryService(self.inventory_repo, self.tx)
        self.requests = RequestService(
            self.requests_repo,
            self.deliveries_repo,
            self.matching,
            self.tx,
        )
        self.assignment = AssignmentService(
            profiles_repo=self.profiles_repo,
            requests_repo=self.requests_repo,
            inventory_repo=self.inventory_repo,
            deliveries_repo=self.deliveries_repo,
            tx=self.tx,
            notifications=self.notifications,
        )
        self.allocation = AllocationService(
            requests_repo=self.requests_repo,
            inventory_repo=self.inventory_repo,
            deliveries_repo=self.deliveries_repo,
            profiles_repo=self.profiles_repo,
            tx=self.tx,
            assignment_service=self.assignment,
            notifications=self.notifications,
        )
        self.expiry = ExpiryService(
            deliveries_repo=self.deliveries_repo,
            profiles_repo=self.profiles_repo,
            requests_repo=self.requests_repo,
            tx=self.tx,
            assignment_service=self.assignment,
        )

    def reset(self) -> None:
        """Reset all in-memory data and notification events."""
        self.store.clear()
        self.notifications.clear()


class AwsProfilesContainer:
    """AWS Lambda container for profile operations using DynamoDB and Cognito JWT claims."""

    def __init__(
        self,
        *,
        profiles_repo: ProfilesRepository | None = None,
        tx: TransactionManager | None = None,
    ) -> None:
        self.auth_mode = resolve_auth_mode(AUTH_MODE_AWS)
        self.tx: TransactionManager = tx or NoOpTransactionManager()
        self.profiles_repo: ProfilesRepository = (
            profiles_repo
            if profiles_repo is not None
            else DynamoDBProfilesRepository.from_table_name()
        )
        self.profiles = ProfileService(self.profiles_repo, self.tx)


def get_container(request: Request) -> AppContainer:
    """Resolve the active AppContainer stored on `app.state`."""
    return request.app.state.container


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    _credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    container: AppContainer = Depends(get_container),
) -> Profile:
    """Authenticate caller strictly according to `container.auth_mode` ('local' or 'aws')."""
    identity = authenticate_request(
        container.auth_mode,
        authorization=authorization,
        aws_event=request.scope.get("aws.event"),
    )
    return container.profiles.get_or_create_profile(identity)
