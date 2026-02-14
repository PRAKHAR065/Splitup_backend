from unittest.mock import MagicMock, patch
from app import ai, schemas

def test_create_expense_ai_flow(client, db_session):
    # 1. Setup users and group
    # We reuse flow from test_api or duplicate logic
    # Signup Users
    client.post("/auth/signup", json={"email": "alice@example.com", "password": "password", "full_name": "Alice"})
    client.post("/auth/signup", json={"email": "bob@example.com", "password": "password", "full_name": "Bob"})
    
    # Login Alice
    login_res = client.post("/auth/token", data={"username": "alice@example.com", "password": "password"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    # Create Group
    g_res = client.post("/groups", json={"name": "TestAI", "member_emails": ["bob@example.com"]}, headers=headers)
    group_id = g_res.json()["id"]

    # 2. Mock the AI Parser
    # We want to return specific data
    mock_parser = MagicMock()
    mock_parser.parse.return_value = ai.ParsedExpense(
        amount_cents=4200,
        currency="USD",
        payer_name="me", # Should resolve to Alice
        participants_names=["Bob"], # Should resolve to Bob
        description="AI expense",
        confidence_score=0.9
    )
    
    with patch("app.ai.get_parser", return_value=mock_parser):
        # 3. Send Request
        res = client.post(
            f"/groups/{group_id}/expenses", 
            json={"nl_text": "I paid 42 for something"}, 
            headers=headers
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["amount_cents"] == 4200
        assert data["description"] == "AI expense"
        
        # Verify splits
        # Alice paid 4200. Participants: Bob.
        # Wait, my logic in create_expense implies "participants" are those who SHARE the cost.
        # If I say "I paid for Bob", usually means Bob owes me everything? Or we split?
        # My prompt says: "participants_names: [list of people involved]".
        # My create_expense logic: "Split equally".
        # If participants=[Bob], and payer=Alice.
        # Logic in crud.create_expense: "num_participants = len(expense.participants)".
        # "share = amount // num_participants".
        # If participants=[Bob], cost is split 1 way? So Bob pays 4200?
        # Yes. Alice paid 4200. Bob consumed 4200. Bob owes Alice 4200.
        
        # Let's check balances
        bal_res = client.get(f"/groups/{group_id}/balances", headers=headers)
        bals = bal_res.json()["balances"]
        
        # Alice (payer): +4200
        # Bob (user2): -4200
        # Need to allow for string keys in JSON
        # Alice ID=?, Bob ID=?
        # We can fetch IDs from setup
        # But asserting one is positive, one negative is enough smoke test
        
        values = list(bals.values())
        assert 4200 in values
        assert -4200 in values

def test_create_expense_ai_fail(client):
    # Setup
    client.post("/auth/signup", json={"email": "carl@example.com", "password": "pwd", "full_name": "Carl"})
    token = client.post("/auth/token", data={"username": "carl@example.com", "password": "pwd"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    g_res = client.post("/groups", json={"name": "G", "member_emails": []}, headers=headers)
    gid = g_res.json()["id"]

    # Mock failure
    mock_parser = MagicMock()
    mock_parser.parse.side_effect = Exception("Model confused")
    
    with patch("app.ai.get_parser", return_value=mock_parser):
         res = client.post(f"/groups/{gid}/expenses", json={"nl_text": "bad input"}, headers=headers)
         assert res.status_code == 400
         assert "AI Parsing failed" in res.json()["detail"]
