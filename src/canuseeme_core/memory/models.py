from dataclasses import dataclass


@dataclass
class Person:
    id: int
    name: str
    created_at: str
    last_seen_at: str | None


@dataclass
class Fact:
    person_id: int
    text: str
    created_at: str


@dataclass
class Summary:
    person_id: int
    text: str
    created_at: str
