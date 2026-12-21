import asyncio

from homeassistant.components.switch import SwitchEntity

from .entity import WS1000DriveEntity, WS1000Entity, drive_device_info


async def async_setup_entry(hass, entry, async_add_entities):
    data = entry.runtime_data
    entities = []

    for drive in data.drives:
        entities.append(WS1000AutoLock(data.coordinator, entry, drive))
        entities.append(WS1000ActuatorLock(data.coordinator, entry, drive))

    entities.extend(
        WS1000OutputSwitch(data.coordinator, entry, output)
        for output in data.outputs
    )
    async_add_entities(entities)


class WS1000OutputSwitch(WS1000Entity, SwitchEntity):
    """Binary heating or cooling output controlled by the WS1000."""

    _attr_name = None

    def __init__(self, coordinator, entry, output):
        super().__init__(coordinator, entry, f"output_{output.object_id}")
        self.output = output

    @property
    def device_info(self):
        return drive_device_info(self.coordinator.hass, self._entry, self.output)

    @property
    def available(self) -> bool:
        return super().available and self.output.object_id in self.coordinator.data["outputs"]

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data["outputs"].get(self.output.object_id)

    async def async_turn_on(self, **kwargs):
        await asyncio.to_thread(self.coordinator.client.short_up, self.output.object_id)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs):
        await asyncio.to_thread(self.coordinator.client.short_down, self.output.object_id)
        await self.coordinator.async_request_refresh()


class WS1000AutoLock(WS1000DriveEntity, SwitchEntity):
    _attr_translation_key = "automatic_lock"

    def __init__(self, coordinator, entry, drive):
        super().__init__(coordinator, entry, drive, f"autolock_{drive.object_id}")

    @property
    def is_on(self):
        return self.drive_status.get("autolock")

    async def async_turn_on(self, **kwargs):
        await asyncio.to_thread(
            self.coordinator.client.set_autolock, self.drive.object_id, True
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs):
        await asyncio.to_thread(
            self.coordinator.client.set_autolock, self.drive.object_id, False
        )
        await self.coordinator.async_request_refresh()


class WS1000ActuatorLock(WS1000DriveEntity, SwitchEntity):
    """Per-actuator lock confirmed by Elsner."""

    _attr_translation_key = "actuator_lock"
    _attr_icon = "mdi:lock"

    def __init__(self, coordinator, entry, drive):
        super().__init__(coordinator, entry, drive, f"actuator_lock_{drive.object_id}")

    @property
    def is_on(self):
        raw = self.drive_status.get("gui_df", {}).get("actuator_lock_info")
        # GUI_DF values: 0 disabled, 1 visible, 2 highlighted/active, 3 alarm.
        # Treat highlighted/active or alarm as locked.
        if raw is None:
            return None
        return raw in (2, 3)

    async def async_turn_on(self, **kwargs):
        await asyncio.to_thread(
            self.coordinator.client.set_actuator_lock,
            self.drive.object_id,
            True,
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs):
        await asyncio.to_thread(
            self.coordinator.client.set_actuator_lock,
            self.drive.object_id,
            False,
        )
        await self.coordinator.async_request_refresh()
