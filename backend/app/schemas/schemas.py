import re
from typing import Literal
from pydantic import BaseModel, EmailStr, field_validator

Role = Literal["org_admin", "analyst", "manager"]

def clean_name(v):
    v = " ".join(str(v).split())
    if len(v) < 2:
        raise ValueError("Name is too short")
    return v

class RegisterIn(BaseModel):
    name: str
    email: EmailStr
    password: str
    organization_name: str

    @field_validator("name", "organization_name")
    @classmethod
    def _names(cls, v):
        return clean_name(v)

    @field_validator("password")
    @classmethod
    def strong(cls, v):
        if len(v) < 10:
            raise ValueError("Password must be at least 10 characters")
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password is too long")
        if not re.search(r"[a-z]", v) or not re.search(r"[A-Z]", v) or not re.search(r"\d", v):
            raise ValueError("Password needs upper and lower case letters and a number")
        return v

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class ProfilePatchIn(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        return clean_name(v)

class OrganizationIn(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        return clean_name(v)

class MemberAddIn(BaseModel):
    email: EmailStr
    role: Role = "analyst"

class AnalystQueryIn(BaseModel):
    source_id: str
    question: str
    conversation_id: str | None = None

    @field_validator("question")
    @classmethod
    def _question(cls, v):
        v = " ".join(str(v).split())
        if len(v) < 3:
            raise ValueError("Please write a fuller question")
        if len(v) > 500:
            raise ValueError("Question is too long (500 characters maximum)")
        return v

    @field_validator("source_id")
    @classmethod
    def _source(cls, v):
        v = str(v).strip()
        if not v:
            raise ValueError("Please choose a data source")
        return v


class ReportIn(BaseModel):
    source_id: str
    report_type: Literal["sales", "revenue", "customer", "product",
                         "forecast"]
    date_from: str | None = None
    date_to: str | None = None
    forecast_months: int = 3

    @field_validator("source_id")
    @classmethod
    def _source(cls, v):
        v = str(v).strip()
        if not v:
            raise ValueError("Please choose a data source")
        return v

    @field_validator("forecast_months")
    @classmethod
    def _months(cls, v):
        if v < 1 or v > 6:
            raise ValueError("forecast_months must be between 1 and 6")
        return v
