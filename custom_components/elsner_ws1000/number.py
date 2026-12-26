from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE

from .entity import WS1000DriveEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data.coordinator
    entities = []

    for drive in entry.runtime_data.drives:
        entities.append(WS1000DrivePositionNumber(coordinator, entry, drive))

        if drive.kind == "blind":
            entities.append(WS1000DriveTiltNumber(coordinator, entry, drive))

    async_add_entities(entities)


class WS1000BaseNumber(WS1000DriveEntity, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def _target_or_actual(self, key: str) -> int | None:
        """Prefer the controller target, including zero, while a target is present."""
        status = self.drive_status
        target = status.get(f"target_{key}")
        return status.get(key) if target is None else target


class WS1000DrivePositionNumber(WS1000BaseNumber):
    _attr_translation_key = "drive_position"
    _attr_icon = "mdi:arrow-expand-vertical"

    def __init__(self, coordinator, entry, drive):
        super().__init__(
            coordinator,
            entry,
            drive,
            f"number_position_{drive.object_id}",
        )

    @property
    def native_value(self):
        return self._target_or_actual("position")

    async def async_set_native_value(self, value):
        position = round(value)

        # The WS1000 B command always sends travel and slat position together.
        # For blinds, both travel end positions also have defined slat end
        # positions in the native Elsner UI. Preserve the current slat target
        # only for intermediate travel positions.
        if self.drive.kind == "blind" and position in (0, 100):
            tilt = position
        else:
            tilt = self._target_or_actual("tilt") or 0

        await self._async_command(
            self.coordinator.client.set_position,
            self.drive.object_id,
            position,
            int(tilt),
            self.drive_status.get("position"),
        )


class WS1000DriveTiltNumber(WS1000BaseNumber):
    _attr_translation_key = "slat_position"
    _attr_icon = "mdi:blinds-horizontal"

    def __init__(self, coordinator, entry, drive):
        super().__init__(
            coordinator,
            entry,
            drive,
            f"number_tilt_{drive.object_id}",
        )

    @property
    def native_value(self):
        return self._target_or_actual("tilt")

    async def async_set_native_value(self, value):
        position = self._target_or_actual("position")
        if position is None:
            return

        await self._async_command(
            self.coordinator.client.set_position,
            self.drive.object_id,
            int(position),
            round(value),
            self.drive_status.get("position"),
        )
