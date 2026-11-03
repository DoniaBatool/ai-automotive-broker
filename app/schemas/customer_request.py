"""
Customer vehicle request --- the data the outreach email is drafted
from (guide Stage 1, CRM_SPEC.md §8.1 incl. Donia's Q-3 additions).

This is the internal shape passed to the AI outreach draft. The public
intake form's validation lives in app/schemas/crm.py (IntakeRequestIn).
"""
from __future__ import annotations

from datetime import date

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
    vehicle_condition: str = "either"  # new | used | either
    preferred_colour: str | None = None
    needed_by: date | None = None
    required_features: str | None = None
    budget: float | None = None
    budget_currency: str | None = None
    requirements: str | None = None
