from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NoteText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
NoteScope = Annotated[
    str,
    StringConstraints(
        pattern=r"^(ALL|WEEKEND|BUSINESS_HOURS|DAILY_\d{2}_\d{2}_TO_\d{2}_\d{2}|DATE_RANGE:\d{4}-\d{2}-\d{2}:\d{4}-\d{2}-\d{2})$"
    ),
]
NoteOutcome = Literal["DO_NOT_CONTACT", "CONFIRMED_LEAVE", "ALLOWS_CONTACT", "REQUIRES_RESCHEDULE", "UNCLEAR"]
SourceType = Literal["CUSTOMER_EXPLICIT", "SALES_CONFIRMED", "IMPORTED"]


class CustomerNoteOut(BaseModel):
    note_id: str
    note_text: str
    note_scope: str
    note_outcome: NoteOutcome
    source_type: SourceType
    note_updated_at: str
    verified: bool


class WorkingHour(BaseModel):
    start: str
    end: str


class CustomerMemoryOut(BaseModel):
    customer_id: str
    customer_notes: list[CustomerNoteOut]
    working_hours: list[WorkingHour]
    weekend_days: list[str]
    data_quality: Literal["verified", "partial", "unknown"]
    missing_data: list[str]


class CustomerNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_text: NoteText
    note_scope: NoteScope = Field(default="ALL", description="ALL / WEEKEND / BUSINESS_HOURS / DAILY_HH_MM_TO_HH_MM / DATE_RANGE:YYYY-MM-DD:YYYY-MM-DD")
    note_outcome: NoteOutcome
    source_type: SourceType = "CUSTOMER_EXPLICIT"
    verified: bool = False
