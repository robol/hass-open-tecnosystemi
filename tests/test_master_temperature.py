"""Master target temperatures: climate UI and the public client API."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from homeassistant.components.climate import ClimateEntityFeature, HVACMode
from homeassistant.exceptions import HomeAssistantError

from custom_components.open_pico.climate import PolarisMainClimate


@pytest.fixture
def master(polaris_coordinator, monkeypatch):
    monkeypatch.setattr(
        "custom_components.open_pico.polaris_coordinator.asyncio.sleep", AsyncMock()
    )
    polaris_coordinator.client.update_cu = AsyncMock()
    polaris_coordinator.data.device.f_inv = -1
    polaris_coordinator.data.device.f_est = 1
    return PolarisMainClimate(polaris_coordinator)


def test_master_exposes_target_instead_of_measured_temperature(master):
    assert master.supported_features & ClimateEntityFeature.TARGET_TEMPERATURE
    assert master.native_target_temperature == 21
    assert master.native_current_temperature is None
    assert (master.min_temp, master.max_temp, master.target_temperature_step) == (16, 31, 1)


@pytest.mark.parametrize("temperature", [16, 23, 31, 21.5])
async def test_temperature_delegates_to_public_api(master, polaris_coordinator, temperature):
    dev = polaris_coordinator.data.device
    dev.is_off = True
    dev.is_cooling = True
    dev.operating_mode = 2

    await master.async_set_temperature(temperature=temperature)

    polaris_coordinator.client.update_cu.assert_awaited_once_with(
        t_can=temperature, is_off=None, is_cooling=None, operating_mode=None,
    )
    # A sent command must not overwrite the reported setpoint in either cache.
    assert master.native_target_temperature == 21
    assert polaris_coordinator.client.device.t_can == 21
    polaris_coordinator.async_request_refresh.assert_awaited_once()
    asyncio.sleep.assert_awaited_once_with(polaris_coordinator._command_delay)


@pytest.mark.parametrize("mode,off,cool,op", [
    (HVACMode.HEAT, 0, 0, 0),
    (HVACMode.COOL, 0, 1, 1),
    (HVACMode.DRY, 0, 1, 2),
    (HVACMode.FAN_ONLY, 0, 1, 3),
    (HVACMode.OFF, 1, None, None),
])
async def test_temperature_and_mode_use_one_complete_command(
    master, polaris_coordinator, mode, off, cool, op,
):
    dev = polaris_coordinator.data.device
    dev.is_cooling = True
    dev.operating_mode = 2

    await master.async_set_temperature(temperature=24, hvac_mode=mode)

    polaris_coordinator.client.update_cu.assert_awaited_once_with(
        t_can=24, is_off=bool(off), is_cooling=cool, operating_mode=op,
    )
    polaris_coordinator.async_request_refresh.assert_awaited_once()


async def test_missing_temperature_sends_nothing(master, polaris_coordinator):
    await master.async_set_temperature()
    polaris_coordinator.client.update_cu.assert_not_called()
    polaris_coordinator.async_request_refresh.assert_not_called()


async def test_public_api_is_called_under_existing_lock(master, polaris_coordinator):
    async def send(**settings):
        assert polaris_coordinator._tcp_lock.locked()
        assert settings["t_can"] == 23

    polaris_coordinator.client.update_cu.side_effect = send
    await master.async_set_temperature(temperature=23)
    assert not polaris_coordinator._tcp_lock.locked()


async def test_transport_exception_releases_lock(master, polaris_coordinator):
    polaris_coordinator.client.update_cu.side_effect = OSError("Disconnected")
    with pytest.raises(OSError, match="Disconnected"):
        await master.async_set_temperature(temperature=23)
    assert not polaris_coordinator._tcp_lock.locked()
    assert master.native_target_temperature == 21


async def test_without_cached_state_does_not_send_defaults(master, polaris_coordinator):
    polaris_coordinator.data = None
    with pytest.raises(HomeAssistantError, match="No Polaris state"):
        await master.async_set_temperature(temperature=23)
    polaris_coordinator.client.update_cu.assert_not_called()


@pytest.mark.parametrize("temperature", [15, 32, float("nan"), float("inf")])
async def test_invalid_target_does_not_send(master, polaris_coordinator, temperature):
    with pytest.raises(HomeAssistantError, match="between"):
        await master.async_set_temperature(temperature=temperature)
    polaris_coordinator.client.update_cu.assert_not_called()


async def test_ui_target_follows_polled_state(master, polaris_coordinator):
    await master.async_set_temperature(temperature=23)
    polaris_coordinator.data.device.t_can = 23
    master._handle_coordinator_update()
    assert master.native_target_temperature == 23


async def test_cloud_entry_uses_same_public_api(master, polaris_coordinator):
    polaris_coordinator._cloud = True
    await master.async_set_temperature(temperature=23)
    polaris_coordinator.client.update_cu.assert_awaited_once_with(
        t_can=23, is_off=None, is_cooling=None, operating_mode=None,
    )
    polaris_coordinator.async_request_refresh.assert_awaited_once()
