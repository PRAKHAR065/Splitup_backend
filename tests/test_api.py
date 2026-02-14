def test_read_main(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Welcome to SplitUp API"}

def test_signup_flow(client):
    # Signup
    response = client.post("/auth/signup", json={"email": "test@example.com", "password": "password", "full_name": "Test User"})
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "test@example.com"
    assert "id" in data

    # Login
    response = client.post("/auth/token", data={"username": "test@example.com", "password": "password"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    
    return token, data["id"]

def test_create_group_and_expense_flow(client):
    # 1. Create Users
    user1_token, user1_id = test_signup_flow(client)
    
    client.post("/auth/signup", json={"email": "user2@example.com", "password": "password", "full_name": "User Two"})
    # Login user2 to get ID or just rely on email? Group create needs emails.
    
    # 2. Create Group
    headers = {"Authorization": f"Bearer {user1_token}"}
    response = client.post("/groups", json={"name": "Trip", "member_emails": ["user2@example.com"]}, headers=headers)
    assert response.status_code == 200
    group_data = response.json()
    group_id = group_data["id"]
    assert len(group_data["members"]) == 2

    # 3. Add Expense
    # User 1 paid 1000 cents ($10), split between both (500 each)
    expense_payload = {
        "amount_cents": 1000,
        "currency": "USD",
        "payer_id": user1_id,
        "participants": [user1_id, group_data["members"][1]["id"]],
        "description": "Lunch"
    }
    response = client.post(f"/groups/{group_id}/expenses", json=expense_payload, headers=headers)
    assert response.status_code == 200
    expense_data = response.json()
    assert expense_data["amount_cents"] == 1000

    # 4. Check Balances
    response = client.get(f"/groups/{group_id}/balances", headers=headers)
    assert response.status_code == 200
    balances = response.json()["balances"]
    # User 1 paid 1000, share is 500. So User 1 is owed 500.
    # User 2 paid 0, share is 500. So User 2 owes 500 (-500).
    
    assert str(user1_id) in balances
    assert balances[str(user1_id)] == 500
    
    user2_id = group_data["members"][1]["id"]
    assert str(user2_id) in balances
    assert balances[str(user2_id)] == -500

    # 5. Idempotency Test
    idem_headers = headers.copy()
    idem_headers["Idempotency-Key"] = "unique-key-123"
    
    response1 = client.post(f"/groups/{group_id}/expenses", json=expense_payload, headers=idem_headers)
    assert response1.status_code == 200
    id1 = response1.json()["id"]
    
    response2 = client.post(f"/groups/{group_id}/expenses", json=expense_payload, headers=idem_headers)
    assert response2.status_code == 200
    id2 = response2.json()["id"]
    
    assert id1 == id2 # Same ID returned
