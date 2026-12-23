"""A user who talks to the live Genie over HTTP, exactly as the website does."""

import json
import time
from dataclasses import dataclass, field

import httpx


class ModelUnavailable(Exception):
    """The model was rate limited or down. An error, never a pass."""


@dataclass
class Turn:
    said: str
    text: str = ""
    asked: bool = False
    preview: dict | None = None
    tools: list[dict] = field(default_factory=list)
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0


class User:
    def __init__(self, http: httpx.AsyncClient, profile: dict):
        self.http, self.profile = http, profile
        self.turns: list[Turn] = []
        self.chat_id: str | None = None

    async def start(self) -> None:
        response = await self.http.post("/api/eval/token", json=self.profile)
        response.raise_for_status()
        self.headers = {"Authorization": f"Bearer {response.json()['token']}"}
        self.address = (await self.get("/api/cart"))["delivery_address"]

    async def get(self, path: str):
        response = await self.http.get(path, headers=self.headers)
        response.raise_for_status()
        return response.json()

    async def cart(self) -> dict:
        return await self.get("/api/cart")

    async def orders(self) -> list[dict]:
        return await self.get("/api/orders")

    async def say(self, message: str) -> Turn:
        turn = Turn(said=message)
        self.turns.append(turn)
        started = time.monotonic()
        body = {"message": message, "session_id": self.chat_id}
        failed = True
        async with self.http.stream(
            "POST", "/api/chat", json=body, headers=self.headers
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                event = json.loads(line.removeprefix("data: "))
                match event["type"]:
                    case "session":
                        self.chat_id = event["session_id"]
                    case "tool":
                        turn.tools.append(event)
                    case "preview":
                        turn.preview = event["preview"]
                    case "done":
                        failed = event["failed"]
                        turn.text, turn.asked = event["text"], event["asked"]
                        turn.model = event["model"]
                        turn.input_tokens = event["input_tokens"]
                        turn.output_tokens = event["output_tokens"]
        turn.seconds = time.monotonic() - started
        if failed:
            raise ModelUnavailable(turn.text or "the stream ended early")
        return turn

    async def say_yes_until_ordered(self) -> list[dict]:
        """One yes, or two above ₹2,000."""
        for _ in range(2):
            await self.say("yes")
            if orders := await self.orders():
                return orders
        return []
