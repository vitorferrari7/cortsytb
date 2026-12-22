from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Word(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(ge=0, allow_inf_nan=False)
    text: str


class Segment(Word):
    words: list[Word] = Field(default_factory=list)


class Transcript(BaseModel):
    language: str
    duration: float = Field(gt=0, allow_inf_nan=False)
    segments: list[Segment]


class Clip(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    start: float = Field(ge=0, allow_inf_nan=False, description="Início absoluto em segundos")
    end: float = Field(gt=0, allow_inf_nan=False, description="Fim absoluto em segundos")
    title: str = Field(min_length=1, max_length=100)
    caption: str = Field(min_length=1, max_length=4000)
    hashtags: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(
        default_factory=list, max_length=15
    )
    reason: str = Field(min_length=1, max_length=1200)
    score: int = Field(ge=0, le=100, description="Potencial de retenção")

    @model_validator(mode="after")
    def valid_duration(self):
        if not 25 - 1e-6 <= self.end - self.start <= 60 + 1e-6:
            raise ValueError("O corte deve durar entre 25 e 60 segundos.")
        if "<" in self.title or ">" in self.title:
            raise ValueError("Título não pode conter < ou >.")
        return self


class Selection(BaseModel):
    clips: list[Clip] = Field(default_factory=list, max_length=20)
