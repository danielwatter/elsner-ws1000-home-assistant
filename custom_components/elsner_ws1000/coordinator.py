from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .protocol import WS1000Client, WS1000Drive, WS1000Error, WS1000Output

_LOGGER = logging.getLogger(__name__)


class WS1000Coordinator(DataUpdateCoordinator[dict]):
    def __init__(
        self,
        hass: HomeAssistant,
        client: WS1000Client,
        drives: list[WS1000Drive],
        scan_interval: int,
        outputs: list[WS1000Output],
    ) -> None:
        super().__init__(
            hass,
            logger=_LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.actuators = (*drives, *outputs)

    async def _async_update_data(self) -> dict:
        try:
            weather = await asyncio.to_thread(self.client.read_weather)
            # Missing slots are unavailable. A valid output state can still be None.
            statuses = {}
            output_states = {}
            for device in self.actuators:
                is_drive = isinstance(device, WS1000Drive)
                if is_drive:
                    read, states = self.client.read_status, statuses
                else:
                    read, states = self.client.read_output_state, output_states
                try:
                    states[device.object_id] = await asyncio.to_thread(
                        read, device.object_id, wireless=device.wireless
                    )
                except (OSError, WS1000Error) as exc:
                    if is_drive and not device.wireless:
                        raise
                    _LOGGER.debug("Actuator %s unavailable: %s", device.object_id, exc)
            return {"weather": weather, "drives": statuses, "outputs": output_states}
        except Exception as exc:
            raise UpdateFailed(str(exc)) from exc
