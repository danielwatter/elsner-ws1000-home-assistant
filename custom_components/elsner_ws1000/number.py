from __future__ import annotations

import asyncio

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE

from .entity import WS1000DriveEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data.coordinator
    entities = []

    for drive in entry.runtime_data.drives:
        entities.append(
            WS1000DrivePositionNumber(coordinator, entry, drive)
        )

        if drive.kind == "blind":
            entities.append(
                WS1000DriveTiltNumber(coordinator, entry, drive)
            )

    async_add_entities(entities)


class WS1000BaseNumber(WS1000DriveEntity, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER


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
        # Prefer the WS1000 target value. When the controller has no active
        # target, fall back to the actual position. This mirrors the Elsner
        # app display.
        status = self.drive_status
        value = status.get("target_position")
        if value is None:
            value = status.get("position")
        return value

    async def async_set_native_value(self, value):
        status = self.drive_status
        position = int(round(value))

        # The WS1000 B command always sends travel and slat position together.
        # For blinds, both travel end positions also have defined slat end
        # positions in the native Elsner UI. Preserve the current slat target
        # only for intermediate travel positions.
        if self.drive.kind == "blind" and position in (0, 100):
            tilt = position
        else:
            tilt = status.get("target_tilt")
            if tilt is None:
                tilt = status.get("tilt")
            if tilt is None:
                tilt = 0

        await asyncio.to_thread(
            self.coordinator.client.set_position,
            self.drive.object_id,
            position,
            int(tilt),
        )
        await self.coordinator.async_request_refresh()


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
        # Prefer the target slat value. If no valid target is reported, use
        # the actual slat position, like the Elsner app.
        status = self.drive_status
        value = status.get("target_tilt")
        if value is None:
            value = status.get("tilt")
        return value

    async def async_set_native_value(self, value):
        status = self.drive_status

        # Preserve the currently known travel position when only the slat
        # slider is changed.
        position = status.get("target_position")
        if position is None:
            position = status.get("position")

        if position is None:
            return

        await asyncio.to_thread(
            self.coordinator.client.set_position,
            self.drive.object_id,
            int(position),
            int(round(value)),
        )
        await self.coordinator.async_request_refresh()
