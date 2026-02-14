from fastapi import FastAPI
from app.config import settings

app = FastAPI(title="SplitUp Backend Service")

from fastapi import FastAPI, Depends, HTTPException, status, Header
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import timedelta
from app import models, schemas, crud, auth, database
from app.auth import get_current_user

# Create tables (temporary, use alembic in prod)
models.Base.metadata.create_all(bind=database.engine)

app = FastAPI(title="SplitUp Backend Service")

@app.get("/")
def health():
    return {"status": "SplitUp API is running"}

@app.post("/auth/signup", response_model=schemas.UserResponse)
def signup(user: schemas.UserCreate, db: Session = Depends(database.get_db)):
    db_user = crud.get_user_by_email(db, email=user.email)
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    return crud.create_user(db=db, user=user)

from fastapi.security import OAuth2PasswordRequestForm

@app.post("/auth/token", response_model=schemas.Token)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(database.get_db)):
    user = crud.get_user_by_email(db, form_data.username)
    if not user or not auth.verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = auth.create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/groups", response_model=schemas.GroupResponse)
def create_group(group: schemas.GroupCreate, current_user: models.User = Depends(get_current_user), db: Session = Depends(database.get_db)):
    return crud.create_group(db=db, group=group, current_user_id=current_user.id)

@app.get("/groups/{group_id}", response_model=schemas.GroupResponse)
def read_group(group_id: int, current_user: models.User = Depends(get_current_user), db: Session = Depends(database.get_db)):
    db_group = crud.get_group(db, group_id=group_id)
    if db_group is None:
        raise HTTPException(status_code=404, detail="Group not found")
    # TODO: Check if user is member
    return db_group

@app.post("/groups/{group_id}/expenses", response_model=schemas.ExpenseResponse)
def create_expense(
    group_id: int, 
    expense: schemas.ExpenseCreate, 
    idempotency_key: Optional[str] = Header(None),
    current_user: models.User = Depends(get_current_user), 
    db: Session = Depends(database.get_db)
):
    # Validate group
    db_group = crud.get_group(db, group_id=group_id)
    if not db_group:
         raise HTTPException(status_code=404, detail="Group not found")

    # AI Parsing Logic
    if expense.nl_text:
        try:
            from app import ai
            parser = ai.get_parser()
            parsed = parser.parse(expense.nl_text)
            
            # Map payer
            payer_name = parsed.payer_name or "me"
            payer_id = crud.resolve_user(db, group_id, payer_name, current_user.id)
            if not payer_id:
                raise HTTPException(status_code=400, detail=f"Could not resolve payer: {payer_name}")
            
            # Map participants
            participant_ids = []
            if not parsed.participants_names:
                # Implied: all members? Or just me? Logic says "split equally" usually implies all or mentioned.
                # If parsed.participants_names is empty, maybe default to all group members?
                # Or if the text says "for dinner", usually implies everyone present.
                # Let's default to ALL group members if none specified.
                participant_ids = [m.id for m in db_group.members]
            else:
                for name in parsed.participants_names:
                    uid = crud.resolve_user(db, group_id, name, current_user.id)
                    if not uid:
                         raise HTTPException(status_code=400, detail=f"Could not resolve participant: {name}")
                    participant_ids.append(uid)
            
            # Update expense object
            expense.amount_cents = parsed.amount_cents
            expense.currency = parsed.currency
            expense.payer_id = payer_id
            expense.participants = list(set(participant_ids)) # Dedupe
            expense.description = parsed.description or expense.nl_text
            
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"AI Parsing failed: {str(e)}")

    # Validation for Structured Data (or Post-Validation)
    if not expense.amount_cents or not expense.payer_id or not expense.participants:
        raise HTTPException(status_code=422, detail="Missing required fields (amount, payer, participants) or AI failed to extract them.")
    
    # Verify payer and participants are in group
    member_ids = [m.id for m in db_group.members]
    if expense.payer_id not in member_ids:
        raise HTTPException(status_code=400, detail="Payer is not a member of this group")
    for pid in expense.participants:
        if pid not in member_ids:
             raise HTTPException(status_code=400, detail=f"Participant {pid} is not a member of this group")

    return crud.create_expense(db=db, expense=expense, group_id=group_id, idempotency_key=idempotency_key)

from fastapi import BackgroundTasks

@app.post("/groups/{group_id}/settlement")
def trigger_settlement(
    group_id: int, 
    background_tasks: BackgroundTasks,
    current_user: models.User = Depends(get_current_user), 
    db: Session = Depends(database.get_db)
):
    # Check group exists
    if not crud.get_group(db, group_id):
        raise HTTPException(status_code=404, detail="Group not found")
        
    job = crud.create_job(db, "settlement", {"group_id": group_id})
    from app import jobs
    background_tasks.add_task(jobs.process_job, job.id)
    return {"job_id": job.id, "status": "pending"}

@app.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    current_user: models.User = Depends(get_current_user), 
    db: Session = Depends(database.get_db)
):
    job = crud.get_job(db, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@app.get("/groups/{group_id}/settlements/latest")
def get_latest_settlement_for_group(
    group_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(database.get_db)
):
    st = crud.get_latest_settlement(db, group_id)
    if not st:
        raise HTTPException(status_code=404, detail="No settlement found")
    return st
