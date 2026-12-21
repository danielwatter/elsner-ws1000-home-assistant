from __future__ import annotations
import asyncio
from datetime import timedelta
import logging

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
        self.drives = drives
        self.outputs = outputs

    async def _async_update_data(self) -> dict:
        try:
            weather = await asyncio.to_thread(self.client.read_weather)
            statuses = {}
            for drive in self.drives:
                try:
                    statuses[drive.object_id] = await asyncio.to_thread(
                        self.client.read_status, drive.object_id, wireless=drive.wireless
                    )
                except (OSError, WS1000Error) as exc:
                    if not drive.wireless:
                        raise
                    _LOGGER.debug("RF drive %s unavailable: %s", drive.object_id, exc)

            # A missing slot is unavailable. A valid reply may still give an unknown state.
            output_states = {}
            for output in self.outputs:
                try:
                    output_states[output.object_id] = await asyncio.to_thread(
                        self.client.read_output_state, output.object_id, wireless=output.wireless
                    )
                except (OSError, WS1000Error) as exc:
                    _LOGGER.debug("Output %s unavailable: %s", output.object_id, exc)
            return {"weather": weather, "drives": statuses, "outputs": output_states}
        except Exception as exc:
            raise UpdateFailed(str(exc)) from exc
