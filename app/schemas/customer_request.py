"""
Customer vehicle request, captured from the HubSpot-hosted form
(Stage 1) and delivered to the backend via webhook (Stage 2).

NOTE: exact fields must be confirmed with the client (guide Stage 1) ---
this is a reasonable starting schema, not final.
"""
from __future__ import annotations

from pydantic import BaseModel, EmailStr


class CustomerRequest(BaseModel):
    customer_id: str
    customer_name: str
    customer_email: EmailStr
    customer_phone: str | None = None
    vehicle_make: str
    vehicle_model: str
    year: int
    trim: str | None = None
    required_features: str | None = None
    budget: float | None = None
    requirements: str | None = None
