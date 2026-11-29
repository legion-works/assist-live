import re
from collections.abc import Iterable

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN


@callback
def fallback_issue(
    hass: HomeAssistant, entry_id: str, part: str, entity_id: str, active: bool
) -> None:
    key = f"fallback_{part}_unavailable"
    issue_id = f"{entry_id}_{key}"
    if active:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=key,
            translation_placeholders={"entity": entity_id},
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


@callback
def speaker_destination_issue(
    hass: HomeAssistant, entry_id: str, active: bool = True
) -> None:
    if not active:
        ir.async_delete_issue(hass, DOMAIN, f"{entry_id}_speaker_destination")
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"{entry_id}_speaker_destination",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="speaker_destination",
    )


@callback
def stored_state_issue(hass: HomeAssistant, entry_id: str, active: bool) -> None:
    issue_id = f"{entry_id}_invalid_stored_state"
    if active:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="invalid_stored_state",
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


@callback
def remove_legacy_satellite_issues(hass: HomeAssistant) -> None:
    # Core can reload an inactive issue with only its ID, and downloads include
    # issues for every entry in the domain.
    for domain, issue_id in tuple(ir.async_get(hass).issues):
        if domain == DOMAIN and (
            issue_id.endswith("_events")
            or re.fullmatch(r".+_tts_unknown_tts_voice_.+", issue_id, re.DOTALL)
        ):
            ir.async_delete_issue(hass, DOMAIN, issue_id)


def satellite_positions(keys: Iterable[str]) -> dict[str, int]:
    return {key: position for position, key in enumerate(keys, 1)}


def satellite_label(position: int) -> str:
    return f"satellite {position}"


@callback
def event_stream_issue(
    hass: HomeAssistant, entry_id: str, position: int, active: bool
) -> None:
    issue_id = f"{entry_id}_events_{position}"
    if active:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="event_stream_unavailable",
            translation_placeholders={"satellite": satellite_label(position)},
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


@callback
def update_issues(
    hass: HomeAssistant,
    entry_id: str,
    healthy: bool,
    selected: list[str],
    owned: set[str],
) -> None:
    shared = any(selected.count(pipeline_id) > 1 for pipeline_id in owned)
    for kind, active in (
        ("server_unavailable", not healthy),
        ("shared_pipeline", shared),
    ):
        issue_id = f"{entry_id}_{kind}"
        if active:
            ir.async_create_issue(
                hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=kind,
            )
        else:
            ir.async_delete_issue(hass, DOMAIN, issue_id)
