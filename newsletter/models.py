from datetime import date, time, timedelta

from pydantic import BaseModel, Field, HttpUrl, model_validator


KINDS = ("movie", "musical")
QUOTAS = {"movie": 3, "musical": 2}


def weekend(issue: date) -> tuple[date, date]:
    if issue.weekday() != 0:
        raise ValueError("발행 기준일은 월요일이어야 합니다.")
    return issue + timedelta(days=5), issue + timedelta(days=6)


class Evidence(BaseModel):
    id: str
    url: HttpUrl
    field: str
    text: str


class Screening(BaseModel):
    day: date
    time: time
    venue: str = Field(min_length=1)
    region: str = Field(min_length=1)
    evidence: Evidence


class Candidate(BaseModel):
    id: str
    kind: str
    title: str
    synopsis: str = ""
    director: str = ""
    cast: list[str] = Field(default_factory=list)
    audience: int | None = Field(default=None, ge=0)
    evidence: list[Evidence] = Field(default_factory=list)
    sessions: list[Screening] = Field(default_factory=list)
    revival: Evidence | None = None
    poster_path: str | None = None


class Snapshot(BaseModel):
    issue: date
    collected_at: str
    sources: dict[str, str]
    candidates: list[Candidate]
    raw: list[dict] = Field(default_factory=list)


class Notes(BaseModel):
    details: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class QualityBreakdown(BaseModel):
    theme_and_structure: int = Field(ge=0, le=25)
    direction_performance_music: int = Field(ge=0, le=25)
    originality: int = Field(ge=0, le=10)


class Score(BaseModel):
    quality: int = Field(ge=0, le=60)
    preference: int = Field(ge=0, le=15)
    reason: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    quality_breakdown: QualityBreakdown | None = None

    @model_validator(mode="after")
    def use_breakdown_total(self):
        if self.quality_breakdown is not None:
            self.quality = sum(self.quality_breakdown.model_dump().values())
        return self


class Prose(BaseModel):
    synopsis: str = Field(min_length=1, max_length=650)
    recommendation: str = Field(min_length=1, max_length=500)
    synopsis_evidence: list[str] = Field(min_length=1)
    recommendation_evidence: list[str] = Field(min_length=1)


class Review(BaseModel):
    passed: bool
    issues: list[str]


class Heading(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    introduction: str = Field(min_length=1, max_length=300)
