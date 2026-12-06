from tests.conftest import add_agent


async def test_ticket_crud(client):
    created = await client.post("/api/v1/tickets", json={"subject": "Printer is down", "description": "Floor 2", "priority": "high"})
    assert created.status_code == 201, created.text
    ticket = created.json()
    me = (await client.get("/api/v1/auth/me")).json()
    assert ticket["status"] == "open" and ticket["tenant_id"] == me["tenant_id"] and ticket["created_by_id"] == me["id"]

    patched = await client.patch(f"/api/v1/tickets/{ticket['id']}", json={"status": "closed"})
    assert patched.json()["status"] == "closed" and patched.json()["subject"] == "Printer is down"

    assert (await client.get("/api/v1/tickets", params={"status": "closed"})).json()["total"] == 1
    assert (await client.get("/api/v1/tickets", params={"status": "open"})).json()["total"] == 0

    assert (await client.delete(f"/api/v1/tickets/{ticket['id']}")).status_code == 204
    assert (await client.get(f"/api/v1/tickets/{ticket['id']}")).status_code == 404


async def test_tenant_id_in_body_is_ignored(client, other):
    """US-1: the tenant comes from the session, never from the request body."""
    bob_tenant = (await other.get("/api/v1/auth/me")).json()["tenant_id"]
    ticket = (await client.post("/api/v1/tickets", json={"subject": "Sneaky", "tenant_id": bob_tenant})).json()
    assert ticket["tenant_id"] != bob_tenant
    assert (await other.get("/api/v1/tickets")).json()["total"] == 0


async def test_tenants_only_see_their_own_tickets(client, other):
    """US-2: tenant isolation. Another tenant's ticket is 404, even when its id is known."""
    ticket_id = (await client.post("/api/v1/tickets", json={"subject": "Acme only"})).json()["id"]
    assert (await other.get(f"/api/v1/tickets/{ticket_id}")).status_code == 404
    assert (await other.patch(f"/api/v1/tickets/{ticket_id}", json={"status": "closed"})).status_code == 404
    assert (await other.delete(f"/api/v1/tickets/{ticket_id}")).status_code == 404
    assert (await other.get("/api/v1/tickets")).json()["total"] == 0
    assert (await client.get(f"/api/v1/tickets/{ticket_id}")).json()["status"] == "open"


async def test_agents_of_the_same_tenant_share_tickets(client):
    async with add_agent(client, "carol@example.com", "Carol") as (_, carol):
        ticket_id = (await carol.post("/api/v1/tickets", json={"subject": "From Carol"})).json()["id"]
        assert (await client.get(f"/api/v1/tickets/{ticket_id}")).status_code == 200


async def test_cannot_assign_to_another_tenants_agent(client, other):
    bob_id = (await other.get("/api/v1/auth/me")).json()["id"]
    response = await client.post("/api/v1/tickets", json={"subject": "x", "assignee_id": bob_id})
    assert response.status_code == 400 and response.json()["detail"]["code"] == "assignee_not_found"


async def test_assignment_notifies_the_assignee_only(client, other):
    """US-3: assigning a ticket notifies the assignee, inside their own tenant only."""
    async with add_agent(client, "carol@example.com", "Carol") as (carol, carol_browser):
        ticket_id = (await client.post("/api/v1/tickets", json={"subject": "VPN broken"})).json()["id"]
        assert (await client.patch(f"/api/v1/tickets/{ticket_id}", json={"assignee_id": carol["id"]})).status_code == 200

        inbox = (await carol_browser.get("/api/v1/notifications", params={"unread": True})).json()
        assert inbox["total"] == 1 and "VPN broken" in inbox["data"][0]["message"]
        assert (await client.get("/api/v1/notifications")).json()["total"] == 0  # not the assigner
        assert (await other.get("/api/v1/notifications")).json()["total"] == 0  # not another tenant

        note_id = inbox["data"][0]["id"]
        assert (await other.post(f"/api/v1/notifications/{note_id}/read")).status_code == 404
        assert (await carol_browser.post(f"/api/v1/notifications/{note_id}/read")).json()["read_at"] is not None
        assert (await carol_browser.get("/api/v1/notifications", params={"unread": True})).json()["total"] == 0

        mine = (await carol_browser.get("/api/v1/tickets", params={"mine": True})).json()
        assert [t["id"] for t in mine["data"]] == [ticket_id]


async def test_tickets_need_sign_in(anon):
    assert (await anon.get("/api/v1/tickets")).status_code == 401
