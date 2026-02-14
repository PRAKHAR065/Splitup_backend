import re
import json
import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional, Tuple, Dict
from pydantic import BaseModel, Field

from app.config import settings

logger = logging.getLogger(__name__)

# Schema expected from LLM
class ParsedExpense(BaseModel):
    amount_cents: int
    currency: str
    payer_name: Optional[str]
    participants_names: List[str]
    description: Optional[str]
    date: Optional[str]
    confidence_score: float = Field(default=1.0) # 0.0 to 1.0

class BaseExpenseParser(ABC):
    @abstractmethod
    def parse(self, text: str) -> ParsedExpense:
        pass

class OpenAIExpenseParser(BaseExpenseParser):
    def __init__(self, api_key: str):
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=api_key)
        except ImportError:
            self.client = None
            logger.warning("openai module not installed.")

    def parse(self, text: str) -> ParsedExpense:
        if not self.client:
             raise RuntimeError("OpenAI client not initialized")
        
        system_prompt = """
You are an intelligent expense parser. Extract structured expense data from the user input.
Output strictly valid JSON.
Schema:
{
  "amount_cents": int (parse amounts to smallest unit, e.g., $10.50 -> 1050),
  "currency": "USD" | "INR" | etc.,
  "payer_name": string (infer from context, e.g., "I paid" -> "me" or explicit name),
  "participants_names": [string] (list of people involved, excluding payer if not explicit, but usually implied everyone),
  "description": string,
  "date": string (ISO 8601 if present, else null),
  "confidence_score": float (0.0 to 1.0)
}
User: "I paid 20 for lunch for me and Bob"
Output: {"amount_cents": 2000, "currency": "USD", "payer_name": "me", "participants_names": ["me", "Bob"], "description": "lunch", "date": null, "confidence_score": 0.95}
"""
        try:
            response = self.client.chat.completions.create(
                model="gpt-3.5-turbo", # Or gpt-4o-mini
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text}
                ],
                temperature=0,
                response_format={"type": "json_object"}
            )
            content = response.choices[0].message.content
            data = json.loads(content)
            return ParsedExpense(**data)
        except Exception as e:
            logger.error(f"OpenAI parsing failed: {e}")
            raise e

class RegexExpenseParser(BaseExpenseParser):
    def parse(self, text: str) -> ParsedExpense:
        # Fallback simplistic regex
        # Pattern: "User1 paid [currency]amount for description"
        # Very rough approximation
        amount_match = re.search(r'(\d+(\.\d+)?)', text)
        if amount_match:
            val = float(amount_match.group(1))
            amount_cents = int(val * 100)
        else:
            raise ValueError("Could not parse amount")

        return ParsedExpense(
            amount_cents=amount_cents,
            currency="USD", # Default
            payer_name="me", # Default
            participants_names=[], # Unknown
            description="Expense (fallback parsed)",
            confidence_score=0.5
        )

class MockExpenseParser(BaseExpenseParser):
    def parse(self, text: str) -> ParsedExpense:
         # Deterministic mock for testing or demo without API key
         return ParsedExpense(
             amount_cents=1500,
             currency="USD",
             payer_name="me",
             participants_names=["Alice", "Bob"],
             description="Mocked expense",
             confidence_score=1.0
         )

def get_parser() -> BaseExpenseParser:
    if settings.OPENAI_API_KEY:
        return OpenAIExpenseParser(settings.OPENAI_API_KEY)
    else:
        logger.warning("No OPENAI_API_KEY found, using Mock/Regex parser.")
        return MockExpenseParser() # Or RegexExpenseParser
