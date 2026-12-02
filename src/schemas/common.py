from pydantic import BaseModel


class Message(BaseModel):
    detail: str


class HealthStatus(BaseModel):
    status: str
    database: str
    cache: str
