from pydantic import BaseModel, EmailStr, Field
from typing import List, Optional
from datetime import datetime

# Token
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None

# User
class UserBase(BaseModel):
    email: EmailStr

class UserCreate(UserBase):
    full_name: str
    password: str

class UserResponse(UserBase):
    id: int
    full_name: str
    class Config:
        from_attributes = True

# Group
class GroupBase(BaseModel):
    name: str

class GroupCreate(GroupBase):
    member_emails: List[EmailStr]

class GroupResponse(GroupBase):
    id: int
    members: List[UserResponse]
    class Config:
        from_attributes = True

# Expense
class ExpenseSplitBase(BaseModel):
    user_id: int
    amount_cents: int

class ExpenseCreate(BaseModel):
    amount_cents: Optional[int] = Field(default=None, gt=0)
    currency: str = "USD"
    payer_id: Optional[int] = None
    participants: Optional[List[int]] = None
    description: Optional[str] = None
    date: Optional[datetime] = None
    nl_text: Optional[str] = None

    @property
    def is_structured(self):
        return self.amount_cents is not None and self.payer_id is not None and self.participants is not None

class ExpenseResponse(BaseModel):
    id: int
    amount_cents: int
    currency: str
    description: Optional[str]
    payer_id: int
    created_at: datetime
    class Config:
        from_attributes = True

# Balances
class Balance(BaseModel):
    user_id: int
    amount_cents: int 

class GroupBalances(BaseModel):
    balances: List[Balance]
