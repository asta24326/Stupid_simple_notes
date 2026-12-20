from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class ToolCall:
    """The model asks to run a tool. arguments is the JSON text exactly as the model wrote it:
    it may be broken, and checking it is the job of our code, not of the client."""

    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ChatMessage:
    """One message of the conversation with the model.
    role "assistant" may carry tool_calls; role "tool" is the result of one call and names it in tool_call_id."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    """A tool as the model sees it: a name, what it is for, and the arguments (a JSON Schema)."""

    name: str
    description: str
    parameters: dict


@dataclass(frozen=True)
class ChatReply:
    """One answer of the model: a text (the loop ends), or tool calls (the loop goes on)."""

    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
