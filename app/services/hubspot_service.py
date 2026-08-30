"""
HubSpot integration --- the CRM / system of record for customer requests
and dealer data (guide Stage 3, Stage 20, Section 43 checklist).

HubSpot stays the *editable* source of truth: never hard-code dealers
here (guide Stage 3, "Important").
"""
from __future__ import annotations

import httpx

from app.schemas.dealer_quote import Dealer
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)

HUBSPOT_BASE_URL = "https://api.hubapi.com"


class HubSpotService:
    def __init__(self) -> None:
        settings = get_settings()
        self._token = settings.hubspot_access_token
        self._dealer_object_type = settings.hubspot_dealer_object_type

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    async def get_active_dealers(self) -> list[Dealer]:
        """Stage 3: retrieve only active/matched dealer records.

        TODO: replace the filter/property names below with the actual
        HubSpot custom-object schema once confirmed with the client
        (Section 43 checklist).
        """
        url = f"{HUBSPOT_BASE_URL}/crm/v3/objects/{self._dealer_object_type}/search"
        payload = {
            "filterGroups": [
                {
                    "filters": [
                        {"propertyName": "status", "operator": "EQ", "value": "active"}
                    ]
                }
            ],
            "properties": ["name", "email", "status"],
            "limit": 100,
        }

        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url, headers=self._headers(), json=payload)
            response.raise_for_status()
            data = response.json()

        dealers = [
            Dealer(
                id=result["id"],
                hubspot_id=result["id"],
                name=result["properties"].get("name", ""),
                email=result["properties"].get("email", ""),
                status=result["properties"].get("status", ""),
            )
            for result in data.get("results", [])
        ]
        log_event(logger, stage="DEALER_PULL", status="SUCCESS", detail=f"count={len(dealers)}")
        return dealers

    async def find_dealer_by_email(self, email: str) -> Dealer | None:
        """Stage 20: confirm the winning dealer's CRM record by email.

        Email is the preferred matching key (guide Stage 16.5 / Stage 29)
        --- more reliable than matching on dealer name.
        """
        url = f"{HUBSPOT_BASE_URL}/crm/v3/objects/{self._dealer_object_type}/search"
        payload = {
            "filterGroups": [
                {"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}
            ],
            "properties": ["name", "email", "status"],
            "limit": 1,
        }

        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url, headers=self._headers(), json=payload)
            response.raise_for_status()
            data = response.json()

        results = data.get("results", [])
        if not results:
            log_event(logger, stage="DEALER_LOOKUP", status="NOT_FOUND", detail=email)
            return None

        result = results[0]
        return Dealer(
            id=result["id"],
            hubspot_id=result["id"],
            name=result["properties"].get("name", ""),
            email=result["properties"].get("email", ""),
            status=result["properties"].get("status", ""),
        )
