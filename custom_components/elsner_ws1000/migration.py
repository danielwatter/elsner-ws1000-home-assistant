from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .entity import controller_device_info, groups_controller_device_info


def cleanup_obsolete_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove obsolete entity-registry entries from earlier schemas."""
    registry = er.async_get(hass)
    obsolete_unique_ids = {
        f"{entry.entry_id}_binary_rain_alarm",
        f"{entry.entry_id}_binary_wind_alarm",
        f"{entry.entry_id}_binary_frost_alarm",
        f"{entry.entry_id}_sensor_wind_speed",
        f"{entry.entry_id}_sensor_wind_speed_ms",
        f"{entry.entry_id}_sensor_wind_speed_kmh",
        f"{entry.entry_id}_sensor_illuminance",
    }

    group_prefix = f"{entry.entry_id}_group_cover_"
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        uid = entity.unique_id
        if uid in obsolete_unique_ids or uid.endswith(("_short_up", "_short_down")):
            registry.async_remove(entity.entity_id)
        elif uid.startswith(group_prefix):
            try:
                group_id = int(uid.removeprefix(group_prefix))
            except ValueError:
                continue
            if group_id >= 20:
                registry.async_remove(entity.entity_id)


def migrate_child_device_identifiers(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> None:
    """Normalize legacy actuator/group device identifiers."""
    registry = dr.async_get(hass)

    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if (DOMAIN, entry.entry_id) in device.identifiers:
            continue

        for identifier in list(device.identifiers):
            if not identifier or identifier[0] != DOMAIN:
                continue

            # Legacy physical actuator identifier:
            #   (DOMAIN, entry_id, object_id)
            if len(identifier) == 3 and identifier[1] == entry.entry_id:
                try:
                    oid = int(identifier[2])
                except (TypeError, ValueError):
                    continue

                if 100 <= oid <= 107:
                    registry.async_update_device(
                        device.id,
                        new_identifiers={(DOMAIN, f"{entry.entry_id}:drive:{oid}")},
                    )
                    break

            # Legacy group identifier:
            #   (DOMAIN, entry_id, "group", object_id)
            if (
                len(identifier) == 4
                and identifier[1] == entry.entry_id
                and identifier[2] == "group"
            ):
                try:
                    gid = int(identifier[3])
                except (TypeError, ValueError):
                    continue

                if 0 <= gid < 20:
                    registry.async_update_device(
                        device.id,
                        new_identifiers={(DOMAIN, f"{entry.entry_id}:group:{gid}")},
                    )
                else:
                    registry.async_remove_device(device.id)
                break


def reparent_existing_group_children(
    hass: HomeAssistant,
    entry: ConfigEntry,
    main_parent_id: str,
) -> None:
    """Recreate old group children under the groups parent with stable entity IDs."""
    registry = dr.async_get(hass)
    prefix = f"{entry.entry_id}:group:"
    for child in list(dr.async_entries_for_parent_device(registry, main_parent_id)):
        group_id = None

        for identifier in child.identifiers:
            if len(identifier) != 2 or identifier[0] != DOMAIN:
                continue

            value = identifier[1]
            if not value.startswith(prefix):
                continue

            try:
                group_id = int(value[len(prefix) :])
            except ValueError:
                group_id = None
            break

        if group_id is None or not 0 <= group_id < 20:
            continue

        registry.async_remove_device(child.id)


def prepare_device_registry(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> tuple[str, str]:
    """Run registry cleanup/migration and return both parent device IDs."""
    cleanup_obsolete_entities(hass, entry)
    registry = dr.async_get(hass)
    main_parent = registry.async_get_or_create(
        config_entry_id=entry.entry_id, **controller_device_info(entry)
    )
    groups_parent = registry.async_get_or_create(
        config_entry_id=entry.entry_id, **groups_controller_device_info(entry)
    )

    migrate_child_device_identifiers(hass, entry)
    reparent_existing_group_children(hass, entry, main_parent.id)

    return main_parent.id, groups_parent.id
