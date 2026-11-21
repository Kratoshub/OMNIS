import re
from enum import StrEnum


class QuestionType(StrEnum):
    GENERAL_KNOWLEDGE = "general_knowledge"
    REPOSITORY_INTELLIGENCE = "repository_intelligence"
    IDENTITY = "identity"
    MISSION = "mission"
    WORLD_AWARENESS = "world_awareness"
    PERSONAL_FACT = "personal_fact"


class QuestionClassifier:
    _identity_patterns = (
        r"\bwho (?:created|made|built|founded) (?:you|u)\b",
        r"\bwho are (?:you|u)\b",
        r"\bwhat is your name\b",
        r"\bwho am i speaking to\b",
        r"\bwhat is omnis\b",
        r"\bwhat are (?:you|u)\b",
        r"\bwhat does omnis mean\b",
        r"\bwhat does omnis stand for\b",
        r"\bwhat is your mission\b",
    )
    _repository_patterns = (
        r"\bwhat calls\b",
        r"\bwho calls\b",
        r"\bwhat depends on\b",
        r"\bwho depends on\b",
        r"\bwhat breaks if\b",
        r"\bimpact of changing\b",
        r"\b(?:this|the) (?:repository|repo|codebase|code base|project)\b",
        r"\bin (?:this|the) (?:repository|repo|codebase|code base)\b",
        r"\bthis (?:function|class|file|module)\b",
        r"\bwhich (?:files|functions|classes) (?:call|use|depend)\b",
        r"\bwhere is .+ implemented\b",
    )
    _mission_patterns = (
        r"\bmy (?:goal|mission|milestone|progress)\b",
        r"\bwhat mission am i working on\b",
        r"\bmission progress\b",
        r"\bmy current mission\b",
    )
    _world_patterns = (
        r"\bwhat happened in\b",
        r"\b(?:latest|recent|current|today.s) (?:news|updates|events)\b",
        r"\bworld awareness\b",
        r"\bwhat is happening in\b",
    )
    _personal_patterns = (
        r"\bwho owns this computer\b",
        r"\bwhat company do i work for\b",
        r"\bwhat did i do\b",
        r"\bwhat did i\b",
        r"\bwhat is my salary\b",
        r"\bwho am i\b",
        r"\bwhat do you know about me\b",
        r"\bhow much do i earn\b",
        r"\bwhere do i work\b",
        r"\bwhat is my\b",
        r"\bwho is my\b",
        r"\bwhen did i\b",
    )

    def classify(self, question: str) -> QuestionType:
        normalized = " ".join(
            re.sub(r"[^\w\s']", " ", question.casefold()).split(),
        )
        if self._matches(normalized, self._identity_patterns):
            return QuestionType.IDENTITY
        if self._matches(normalized, self._repository_patterns):
            return QuestionType.REPOSITORY_INTELLIGENCE
        if self._matches(normalized, self._mission_patterns):
            return QuestionType.MISSION
        if self._matches(normalized, self._world_patterns) or (
            "today" in normalized and any(
                topic in normalized for topic in ("ai", "technology", "tech", "world")
            )
        ):
            return QuestionType.WORLD_AWARENESS
        if self._matches(normalized, self._personal_patterns):
            return QuestionType.PERSONAL_FACT
        return QuestionType.GENERAL_KNOWLEDGE

    @staticmethod
    def _matches(question: str, patterns: tuple[str, ...]) -> bool:
        return any(re.search(pattern, question) for pattern in patterns)
