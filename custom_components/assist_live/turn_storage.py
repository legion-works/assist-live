import asyncio
from typing import NotRequired, TypedDict

from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassEntryKey

from .const import DOMAIN
from .settings import FallbackMetadata


class SavedState(TypedDict):
    version: int
    turns: list[dict[str, str]]
    cursors: dict[str, int]
    endpoint_generation: NotRequired[int]
    fallback_metadata: NotRequired[dict[str, FallbackMetadata]]


type TurnStore = Store[SavedState | list[dict[str, str]]]
_STORE_LOCKS = HassEntryKey[asyncio.Lock](f"{DOMAIN}.turn_store_locks")


def turn_store_lock(hass: HomeAssistant, entry_id: str) -> asyncio.Lock:
    return hass.data.setdefault(_STORE_LOCKS, {}).setdefault(entry_id, asyncio.Lock())


def turn_store(
    hass: HomeAssistant, entry_id: str, *, scoped: bool = False
) -> TurnStore:
    suffix = "turns_endpoint" if scoped else "turns"
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.{suffix}", atomic_writes=True)


async def save_turn_state(store: TurnStore, data: SavedState) -> None:
    # An executor write can continue after cancellation. Keep the caller's lock
    # until the write ends, or it can overwrite a reset for a different server.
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


async def reset_legacy_turn_store(
    hass: HomeAssistant, entry_id: str, generation: int
) -> None:
    store = turn_store(hass, entry_id)
    previous = await store.async_load()
    reset: SavedState = {
        "version": 1,
        "turns": [],
        "cursors": {},
        "endpoint_generation": generation,
    }
    if isinstance(previous, dict) and "fallback_metadata" in previous:
        reset["fallback_metadata"] = previous["fallback_metadata"]
    # HA defers writes at shutdown. Do not change endpoints without a disk check.
    if hass.state is not CoreState.stopping:
        await save_turn_state(store, reset)
        if await turn_store(hass, entry_id).async_load() == reset:
            return
    raise HomeAssistantError(
        translation_domain=DOMAIN, translation_key="turn_store_write_failed"
    )
