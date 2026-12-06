from tests.conftest import PASSWORD, add_agent, new_browser, sign_up


async def test_sign_up_creates_a_tenant(client):
    tenant = (await client.get("/api/v1/tenant")).json()
    assert tenant["name"] == "Acme"
    assert (await client.patch("/api/v1/tenant", json={"name": "Acme Inc"})).json()["name"] == "Acme Inc"


async def test_admin_adds_agents_and_agents_cannot(client):
    async with add_agent(client, "carol@example.com", "Carol") as (agent, carol):
        assert agent["tenant_role"] == "agent"
        assert agent["tenant_id"] == (await client.get("/api/v1/auth/me")).json()["tenant_id"]
        # An agent can see colleagues (to assign tickets) but not manage them.
        assert (await carol.get("/api/v1/tenant/agents")).json()["total"] == 2
        denied = await carol.post("/api/v1/tenant/agents", json={"email": "dave@example.com", "display_name": "Dave", "password": PASSWORD})
        assert denied.status_code == 403
        assert (await carol.get("/api/v1/tenant/usage")).status_code == 403


async def test_agents_list_is_isolated(client, other):
    assert [a["email"] for a in (await other.get("/api/v1/tenant/agents")).json()["data"]] == ["bob@example.com"]
    alice_id = (await client.get("/api/v1/auth/me")).json()["id"]
    assert (await other.patch(f"/api/v1/tenant/agents/{alice_id}", json={"is_active": False})).status_code == 404


async def test_deactivated_agent_is_signed_out(client):
    async with add_agent(client, "carol@example.com", "Carol") as (agent, carol):
        assert (await client.patch(f"/api/v1/tenant/agents/{agent['id']}", json={"is_active": False})).status_code == 200
        assert (await carol.get("/api/v1/tickets")).status_code == 401


async def test_admin_cannot_demote_self(client):
    me = (await client.get("/api/v1/auth/me")).json()
    response = await client.patch(f"/api/v1/tenant/agents/{me['id']}", json={"tenant_role": "agent"})
    assert response.status_code == 400 and response.json()["detail"]["code"] == "cannot_demote_self"


async def test_usage_is_per_tenant(client, other):
    """US-4: usage is attributed to the right tenant."""
    for subject in ("a", "b", "c"):
        await client.post("/api/v1/tickets", json={"subject": subject})
    ticket_id = (await client.get("/api/v1/tickets")).json()["data"][0]["id"]
    await client.patch(f"/api/v1/tickets/{ticket_id}", json={"status": "closed"})
    await other.post("/api/v1/tickets", json={"subject": "globex"})

    usage = (await client.get("/api/v1/tenant/usage")).json()
    assert usage["tenant_name"] == "Acme" and usage["agents"] == 1
    assert (usage["tickets_total"], usage["tickets_open"], usage["tickets_closed"], usage["tickets_last_30_days"]) == (3, 2, 1, 3)
    assert (await other.get("/api/v1/tenant/usage")).json()["tickets_total"] == 1


async def test_platform_admin_sees_all_tenants_usage(client, other):
    assert (await client.get("/api/v1/admin/usage")).status_code == 403
    async with new_browser() as operator:
        await sign_up(operator, "admin@example.com", "Operator", "Platform")  # in ADMIN_EMAILS
        usage = (await operator.get("/api/v1/admin/usage")).json()
        assert [u["tenant_name"] for u in usage] == ["Acme", "Globex", "Platform"]
