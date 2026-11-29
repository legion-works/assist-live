import asyncio
from collections.abc import Awaitable, Mapping
from dataclasses import dataclass
from typing import NotRequired, Protocol, TypedDict

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassEntryKey

from .const import CONF_ENDPOINT_GENERATION, DOMAIN
from .settings import FallbackMetadata


class SavedState(TypedDict):
    version: int
    turns: list[dict[str, str]]
    cursors: dict[str, int]
    endpoint_generation: NotRequired[int]
    endpoint_id: NotRequired[str]
    fallback_metadata: NotRequired[dict[str, FallbackMetadata]]


type TurnState = SavedState | list[dict[str, str]]
type TurnStore = Store[TurnState]
_STORE_LOCKS = HassEntryKey[asyncio.Lock](f"{DOMAIN}.turn_store_locks")


@dataclass(slots=True)
class StoreLockWait:
    seconds: float | None = None


class SaveTurn(Protocol):
    def __call__(
        self, *, lock_wait: StoreLockWait | None = None
    ) -> Awaitable[None]: ...


def turn_store_lock(hass: HomeAssistant, entry_id: str) -> asyncio.Lock:
    return hass.data.setdefault(_STORE_LOCKS, {}).setdefault(entry_id, asyncio.Lock())


def turn_store(
    hass: HomeAssistant, entry_id: str, *, scoped: bool = False
) -> TurnStore:
    suffix = "turns_endpoint" if scoped else "turns"
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.{suffix}", atomic_writes=True)


def stored_generation(data: object) -> int:
    generation = (
        data.get(CONF_ENDPOINT_GENERATION) if isinstance(data, Mapping) else None
    )
    return generation if type(generation) is int and generation >= 0 else 0


def mark_legacy_state(data: TurnState | None, generation: int) -> SavedState | None:
    if isinstance(data, list):
        return {
            "version": 1,
            "turns": data,
            "cursors": {},
            "endpoint_generation": generation,
        }
    if isinstance(data, dict) and "endpoint_generation" not in data:
        return {**data, "endpoint_generation": generation}
    return None


async def save_turn_state(store: TurnStore, data: TurnState) -> None:
    # An executor write can continue after cancellation. Keep the caller's lock
    # until the write ends, or the write can replace a more recent snapshot.
    task = asyncio.create_task(store.async_save(data))
    cancelled = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            cancelled = True
    task.result()
    if cancelled:
        raise asyncio.CancelledError
