from sqlalchemy.orm import Session
from app import models, schemas, auth
from fastapi import HTTPException, status
import datetime

def get_user(db: Session, user_id: int):
    return db.query(models.User).filter(models.User.id == user_id).first()

def get_user_by_email(db: Session, email: str):
    return db.query(models.User).filter(models.User.email == email).first()

def create_user(db: Session, user: schemas.UserCreate):
    hashed_password = auth.get_password_hash(user.password)
    db_user = models.User(email=user.email, full_name=user.full_name, password_hash=hashed_password)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def create_group(db: Session, group: schemas.GroupCreate, current_user_id: int):
    db_group = models.Group(name=group.name)
    db_group.members.append(get_user(db, current_user_id)) # Add creator
    
    for email in group.member_emails:
        user = get_user_by_email(db, email)
        if user and user.id != current_user_id:
            db_group.members.append(user)
    
    db.add(db_group)
    db.commit()
    db.refresh(db_group)
    return db_group

def get_group(db: Session, group_id: int):
    return db.query(models.Group).filter(models.Group.id == group_id).first()

def create_expense(db: Session, expense: schemas.ExpenseCreate, group_id: int, idempotency_key: str = None):
    # Check idempotency
    if idempotency_key:
        existing_expense = db.query(models.Expense).filter(models.Expense.idempotency_key == idempotency_key).first()
        if existing_expense:
            return existing_expense

    db_expense = models.Expense(
        group_id=group_id,
        payer_id=expense.payer_id,
        amount_cents=expense.amount_cents,
        currency=expense.currency,
        description=expense.description,
        idempotency_key=idempotency_key
    )
    db.add(db_expense)
    db.flush() # Get ID

    # Calculate splits (Simplify: Equal split for now, or based on participants)
    if not expense.participants:
         raise HTTPException(status_code=400, detail="Participants required")

    # Basic equal split logic handling remainders
    num_participants = len(expense.participants)
    share = expense.amount_cents // num_participants
    remainder = expense.amount_cents % num_participants

    for i, user_id in enumerate(expense.participants):
        amount = share + (1 if i < remainder else 0)
        db_split = models.ExpenseSplit(
            expense_id=db_expense.id,
            user_id=user_id,
            amount_cents=amount
        )
        db.add(db_split)

    db.commit()
    db.refresh(db_expense)
    return db_expense

def get_balances(db: Session, group_id: int):
    # This logic needs to be robust
    expenses = db.query(models.Expense).filter(models.Expense.group_id == group_id).all()
    balances = {} # user_id -> amount (positive = owed to them, negative = they owe)

    for expense in expenses:
        payer_id = expense.payer_id
        if payer_id not in balances: balances[payer_id] = 0
        balances[payer_id] += expense.amount_cents # They paid, so they are owed this amount (gross)

        for split in expense.splits:
            user_id = split.user_id
            if user_id not in balances: balances[user_id] = 0
            balances[user_id] -= split.amount_cents # They consumed, so they owe this amount

    # Validation: Sum of balances should be 0
    total = sum(balances.values())
    if total != 0:
        print(f"WARNING: Balances do not sum to zero! Sum: {total}")

    return balances

def resolve_user(db: Session, group_id: int, name: str, current_user_id: int) -> Optional[int]:
    # 1. Handle "me" / "I"
    if name.lower() in ["me", "i", "myself"]:
        return current_user_id

    # 2. Search group members
    group = get_group(db, group_id)
    if not group: 
        return None
    
    # Exact match on full name or email
    for member in group.members:
        if member.full_name.lower() == name.lower() or member.email.lower() == name.lower():
            return member.id
            
    # Database partial match (optional, but keep simple for now)
    # Could try checking first name
    for member in group.members:
        first_name = member.full_name.split(" ")[0]
        if first_name.lower() == name.lower():
            return member.id

    return None

def create_job(db: Session, job_type: str, payload: dict):
    from app.models import Job
    import uuid
    job_id = str(uuid.uuid4())
    db_job = Job(id=job_id, type=job_type, payload=payload, status="pending")
    db.add(db_job)
    db.commit()
    db.refresh(db_job)
    return db_job

def get_job(db: Session, job_id: str):
    from app.models import Job
    return db.query(Job).filter(Job.id == job_id).first()

def update_job_status(db: Session, job_id: str, status: str, result: dict = None):
    from app.models import Job
    job = db.query(Job).filter(Job.id == job_id).first()
    if job:
        job.status = status
        if result:
            job.result = result
        db.commit()
        db.refresh(job)
    return job

def create_settlement(db: Session, group_id: int, data: dict):
    from app.models import Settlement
    st = Settlement(group_id=group_id, data=data)
    db.add(st)
    db.commit()
    return st

def get_latest_settlement(db: Session, group_id: int):
    from app.models import Settlement
    return db.query(Settlement).filter(Settlement.group_id == group_id).order_by(Settlement.created_at.desc()).first()

