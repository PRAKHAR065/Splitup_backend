from typing import List, Dict, Any

def calculate_settlements(balances: Dict[int, int]) -> List[Dict[str, Any]]:
    debtors = []
    creditors = []
    
    for uid, amount in balances.items():
        if amount < 0:
            debtors.append({"id": uid, "amount": amount})
        elif amount > 0:
            creditors.append({"id": uid, "amount": amount})
            
    # Sort by magnitude (optional heuristic)
    debtors.sort(key=lambda x: x["amount"]) # Ascending (most negative first)
    creditors.sort(key=lambda x: x["amount"], reverse=True) # Descending (most positive first)
    
    transactions = []
    
    i = 0 # debtor index
    j = 0 # creditor index
    
    while i < len(debtors) and j < len(creditors):
        debtor = debtors[i]
        creditor = creditors[j]
        
        # Amount to settle is min(abs(debtor), creditor)
        amount = min(abs(debtor["amount"]), creditor["amount"])
        
        # Round logic? We use integers, so should be exact.
        
        transactions.append({
            "from_user_id": debtor["id"],
            "to_user_id": creditor["id"],
            "amount_cents": amount,
            "currency": "USD" # Simplified: assume single currency for now
        })
        
        # Update remaining
        debtor["amount"] += amount
        creditor["amount"] -= amount
        
        # If settled, move to next
        if debtor["amount"] == 0:
            i += 1
        if creditor["amount"] == 0:
            j += 1
            
    return transactions
