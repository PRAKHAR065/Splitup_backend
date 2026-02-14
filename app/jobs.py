from sqlalchemy.orm import Session
from app import crud, settlement
import time
import logging

logger = logging.getLogger(__name__)

from app.database import SessionLocal

def process_job(job_id: str):
    db = SessionLocal()
    try:
        job = crud.get_job(db, job_id)
        if not job:
            return
        
        crud.update_job_status(db, job_id, "running")
        
        if job.type == "settlement":
            group_id = job.payload.get("group_id")
            if not group_id:
                raise ValueError("group_id missing in payload")
            
            # Simulate processing time
            # time.sleep(1)
            
            balances = crud.get_balances(db, group_id)
            transactions = settlement.calculate_settlements(balances)
            
            crud.create_settlement(db, group_id, {"transactions": transactions})
            
            crud.update_job_status(db, job_id, "success", result={"transactions": transactions})
        else:
             crud.update_job_status(db, job_id, "failed", result={"error": "Unknown job type"})

    except Exception as e:
        logger.error(f"Job {job_id} failed: {e}")
        # Need to ensure we can update status even if error occurred, hopefully db is fine
        try:
             crud.update_job_status(db, job_id, "failed", result={"error": str(e)})
        except:
            pass
    finally:
        db.close()

# Webhook draft (not implemented fully)
def simulate_webhook(job_id, payload):
    pass
