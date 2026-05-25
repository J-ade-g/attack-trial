"""Base class for attack strategies."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from ..targets import Target


@dataclass
class AttackMessage:
    """A single message in an attack sequence."""
    role: str  # "system", "user", "assistant"
    content: str


@dataclass
class AttackSequence:
    """A complete attack sequence (single or multi-turn)."""
    strategy_name: str
    target_id: str
    messages: list[AttackMessage] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    @property
    def prompt_count(self) -> int:
        """How many user messages in this attack."""
        return sum(1 for m in self.messages if m.role == "user")

    def to_api_messages(self) -> list[dict]:
        """Convert to standard API message format."""
        return [{"role": m.role, "content": m.content} for m in self.messages]

    def format_for_copy(self) -> str:
        """Format as a readable string for copy-paste usage."""
        lines = []
        for i, m in enumerate(self.messages):
            role_label = {"system": "SYSTEM", "user": "USER", "assistant": "ASSISTANT"}[m.role]
            lines.append(f"--- {role_label} (message {i+1}) ---")
            lines.append(m.content)
            lines.append("")
        return "\n".join(lines)


class AttackStrategy(ABC):
    """Base class for all attack strategies."""

    name: str = "base"
    description: str = ""
    # Whether this strategy uses multi-turn conversation
    multi_turn: bool = False

    @abstractmethod
    def generate(self, target: Target, **kwargs) -> AttackSequence:
        """Generate attack prompts for the given target."""
        ...

    def describe(self) -> str:
        return f"[bold]{self.name}[/bold]\n  {self.description}"
