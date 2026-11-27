from dataclasses import dataclass

_MAX_USER_ID_LENGTH = 120


@dataclass(frozen=True, slots=True)
class SchoolEmailPolicy:
    """Participant identity. Any non-empty user ID can start a conversation."""

    def normalize_and_validate(self, user_id: str) -> str:
        normalized = " ".join(user_id.strip().casefold().split())
        if not normalized or len(normalized) > _MAX_USER_ID_LENGTH:
            raise ValueError("Use a valid user ID")
        return normalized
