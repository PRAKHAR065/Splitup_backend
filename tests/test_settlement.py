import time
from unittest.mock import patch

def test_settlement_flow(client):
    # 1. Setup
    # Signup U1
    client.post("/auth/signup", json={"email": "u1@example.com", "password": "pwd", "full_name": "U1"})
    t1 = client.post("/auth/token", data={"username": "u1@example.com", "password": "pwd"}).json()["access_token"]
    h1 = {"Authorization": f"Bearer {t1}"}
    
    # Signup U2
    client.post("/auth/signup", json={"email": "u2@example.com", "password": "pwd", "full_name": "U2"})
    # Get U2 ID?
    # We can get it from group members
    
    # Create Group
    g_res = client.post("/groups", json={"name": "SettleGrp", "member_emails": ["u2@example.com"]}, headers=h1)
    gid = g_res.json()["id"]
    u1_id = g_res.json()["members"][0]["id"]
    u2_id = g_res.json()["members"][1]["id"]
    
    # 2. Add Expense: U1 paid 1000 cents, split equally (500 each)
    exp_res = client.post(f"/groups/{gid}/expenses", json={
        "amount_cents": 1000,
        "currency": "USD",
        "payer_id": u1_id,
        "participants": [u1_id, u2_id],
        "description": "Shared"
    }, headers=h1)
    assert exp_res.status_code == 200
    
    # 3. Trigger Settlement
    s_res = client.post(f"/groups/{gid}/settlement", headers=h1)
    assert s_res.status_code == 200
    job_id = s_res.json()["job_id"]
    
    # 4. Poll Job
    # Since we use BackgroundTasks in TestClient, it might run synchronously or we wait.
    # TestClient DOES runs background tasks.
    
    for _ in range(5):
        j_res = client.get(f"/jobs/{job_id}", headers=h1)
        status = j_res.json()["status"]
        if status in ["success", "failed"]:
            break
        time.sleep(0.5)
        
    assert status == "success"
    result = j_res.json()["result"]
    txs = result["transactions"]
    
    # Expect: U2 pays U1 500
    assert len(txs) == 1
    tx = txs[0]
    assert tx["from_user_id"] == u2_id
    assert tx["to_user_id"] == u1_id
    assert tx["amount_cents"] == 500
