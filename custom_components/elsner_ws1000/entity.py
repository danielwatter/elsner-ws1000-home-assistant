"""Shared Home Assistant entity behavior for the WS1000."""

import asyncio

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import ChildDeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_HOST, DOMAIN, NAME
from .protocol import WS1000Error


def controller_device_info(entry):
    return {
        "identifiers": {(DOMAIN, entry.entry_id)},
        "name": NAME,
        "manufacturer": "Elsner Elektronik",
        "model": "WS1000",
        "configuration_url": f"http://{entry.data[CONF_HOST]}",
    }


def groups_controller_device_info(entry):
    """Return the independent parent device for WS1000 user groups."""
    return {
        "identifiers": {(DOMAIN, f"{entry.entry_id}:groups")},
        "translation_key": "groups_controller",
        "manufacturer": "Elsner Elektronik",
        "model": "WS1000 Groups",
        "configuration_url": f"http://{entry.data[CONF_HOST]}",
    }


def drive_device_info(entry, device) -> ChildDeviceInfo:
    """Keep the original drive identifier for all actuator children."""
    return ChildDeviceInfo(
        identifiers={(DOMAIN, f"{entry.entry_id}:drive:{device.object_id}")},
        name=device.name,
        parent_device_id=entry.runtime_data.actuator_parent_device_id,
    )


def group_device_info(entry, group) -> ChildDeviceInfo:
    """Represent a user group below the groups parent."""
    return ChildDeviceInfo(
        identifiers={(DOMAIN, f"{entry.entry_id}:group:{group.object_id}")},
        name=group.name,
        parent_device_id=entry.runtime_data.groups_parent_device_id,
    )


class WS1000Entity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, unique_suffix: str) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{unique_suffix}"

    async def _async_send(self, command, *args) -> None:
        """Report command failures immediately without another write."""
        if not self.available:
            raise HomeAssistantError("WS1000 device unavailable")
        try:
            await asyncio.to_thread(command, *args)
        except (OSError, WS1000Error) as exc:
            raise HomeAssistantError(f"WS1000 command failed: {exc}") from exc

    async def _async_command(self, command, *args) -> None:
        """Refresh once after a successful command."""
        await self._async_send(command, *args)
        await self.coordinator.async_request_refresh()

    @property
    def device_info(self):
        return controller_device_info(self._entry)


class WS1000DriveEntity(WS1000Entity):
    """All entities for one drive share its status and availability."""

    def __init__(self, coordinator, entry, drive, unique_suffix: str) -> None:
        super().__init__(coordinator, entry, unique_suffix)
        self.drive = drive

    @property
    def device_info(self):
        return drive_device_info(self._entry, self.drive)

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.drive.object_id in self.coordinator.data["drives"]
        )

    @property
    def drive_status(self) -> dict:
        return self.coordinator.data["drives"].get(self.drive.object_id, {})
