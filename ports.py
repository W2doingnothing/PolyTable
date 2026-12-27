"""Optional adapters for seat-scoped playback. No device or audio I/O by default."""
from typing import Protocol

import engine


class VoicePort(Protocol):
    async def speak(self, match: str, seat: int, voice: str, subtitle: str) -> None: ...
    async def recognize(self, match: str, seat: int) -> str: ...
    async def cancel(self, match: str) -> None: ...
    async def playback_finished(self, match: str, sequence: int) -> None: ...


def captions(room,access,view="self"):
    """Use exactly the projected transcript. The moderator is speaker -1."""
    for e in engine.public_room(room,access,view)["events"]:
        yield dict(sequence=e["id"],speaker=e["seat"],subtitle=e["text"])
