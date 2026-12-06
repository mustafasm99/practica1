"""Unit tests: request validation."""

import pytest
from pydantic import ValidationError

from app.schemas.auth import SignUpRequest
from app.schemas.tenant import AgentCreate
from app.schemas.ticket import TicketCreate, TicketPatch

VALID = {"company_name": "  Acme  ", "email": "Ana@Example.com", "password": "long enough password", "display_name": " Ana "}


def test_sign_up_trims_names():
    data = SignUpRequest(**VALID)
    assert (data.company_name, data.display_name) == ("Acme", "Ana")


@pytest.mark.parametrize(("field", "value"), [("company_name", "   "), ("display_name", ""), ("email", "not-an-email"), ("password", "short")])
def test_sign_up_rejects_bad_input(field, value):
    with pytest.raises(ValidationError):
        SignUpRequest(**{**VALID, field: value})


def test_ticket_defaults_and_no_tenant_field():
    ticket = TicketCreate(subject="Printer down", tenant_id=99)
    assert ticket.priority.value == "medium" and ticket.description == "" and ticket.assignee_id is None
    assert "tenant_id" not in ticket.model_dump()  # the tenant always comes from the session


def test_ticket_patch_rejects_unknown_status():
    with pytest.raises(ValidationError):
        TicketPatch(status="deleted")
    assert TicketPatch(status="closed").model_dump(exclude_unset=True) == {"status": "closed"}


def test_agent_role_is_limited():
    with pytest.raises(ValidationError):
        AgentCreate(email="a@example.com", display_name="A", password="long enough password", tenant_role="owner")
