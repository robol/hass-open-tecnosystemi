"""Master target temperatures: climate UI, complete local commands and failures."""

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
    polaris_coordinator.client.pin = "1234"
    polaris_coordinator.client._send_command_with_retry = AsyncMock(return_value={"res": 1})
    polaris_coordinator.data.device.f_inv = -1
    polaris_coordinator.data.device.f_est = 1
    return PolarisMainClimate(polaris_coordinator)


def test_master_exposes_target_instead_of_measured_temperature(master):
    assert master.supported_features & ClimateEntityFeature.TARGET_TEMPERATURE
    assert master.native_target_temperature == 21
    assert master.native_current_temperature is None
    assert (master.min_temp, master.max_temp, master.target_temperature_step) == (16, 31, 1)


@pytest.mark.parametrize("temperature,wire", [(16, 160), (23, 230), (31, 310), (21.5, 215)])
async def test_temperature_preserves_other_settings(master, polaris_coordinator, temperature, wire):
    dev = polaris_coordinator.data.device
    dev.is_off = True
    dev.is_cooling = True
    dev.operating_mode = 2

    await master.async_set_temperature(temperature=temperature)

    send = polaris_coordinator.client._send_command_with_retry
    send.assert_awaited_once_with({
        "c": "upd_cu", "pin": "1234", "is_off": 1, "is_cool": 1,
        "cool_mod": 2, "t_can": wire, "f_inv": -1, "f_est": 1,
    })
    assert type(send.await_args.args[0]["t_can"]) is int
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
    (HVACMode.OFF, 1, 1, 2),
])
async def test_temperature_and_mode_use_one_complete_command(
    master, polaris_coordinator, mode, off, cool, op,
):
    dev = polaris_coordinator.data.device
    dev.is_cooling = True
    dev.operating_mode = 2

    await master.async_set_temperature(temperature=24, hvac_mode=mode)

    polaris_coordinator.client._send_command_with_retry.assert_awaited_once_with({
        "c": "upd_cu", "pin": "1234", "is_off": off, "is_cool": cool,
        "cool_mod": op, "t_can": 240, "f_inv": -1, "f_est": 1,
    })
    polaris_coordinator.client.update_cu.assert_not_called()
    polaris_coordinator.async_request_refresh.assert_awaited_once()


async def test_missing_temperature_sends_nothing(master, polaris_coordinator):
    await master.async_set_temperature()
    polaris_coordinator.client._send_command_with_retry.assert_not_called()
    polaris_coordinator.async_request_refresh.assert_not_called()


async def test_command_is_built_and_sent_under_existing_lock(master, polaris_coordinator):
    async def send(command):
        assert polaris_coordinator._tcp_lock.locked()
        assert command["f_est"] == 7
        return {"res": 1}

    polaris_coordinator.client._send_command_with_retry.side_effect = send
    # Change the cached state after constructing the coroutine: it must be read
    # when the locked send actually runs, not snapshotted at creation time.
    pending = master.async_set_temperature(temperature=23)
    polaris_coordinator.data.device.f_est = 7
    await pending
    assert not polaris_coordinator._tcp_lock.locked()


@pytest.mark.parametrize("response", [None, {}, {"res": 3}, {"res": 4}])
async def test_no_reply_or_rejection_surfaces_as_action_error(master, polaris_coordinator, response):
    polaris_coordinator.client._send_command_with_retry.return_value = response
    with pytest.raises(HomeAssistantError):
        await master.async_set_temperature(temperature=23)
    assert not polaris_coordinator._tcp_lock.locked()
    polaris_coordinator.async_request_refresh.assert_not_called()
    assert master.native_target_temperature == 21


async def test_transport_exception_releases_lock(master, polaris_coordinator):
    polaris_coordinator.client._send_command_with_retry.side_effect = OSError("Disconnected")
    with pytest.raises(OSError, match="Disconnected"):
        await master.async_set_temperature(temperature=23)
    assert not polaris_coordinator._tcp_lock.locked()
    assert master.native_target_temperature == 21


async def test_without_cached_state_does_not_send_defaults(master, polaris_coordinator):
    polaris_coordinator.data = None
    with pytest.raises(HomeAssistantError, match="No Polaris state"):
        await master.async_set_temperature(temperature=23)
    polaris_coordinator.client._send_command_with_retry.assert_not_called()


@pytest.mark.parametrize("temperature", [15, 32, float("nan"), float("inf")])
async def test_invalid_target_does_not_send(master, polaris_coordinator, temperature):
    with pytest.raises(HomeAssistantError, match="between"):
        await master.async_set_temperature(temperature=temperature)
    polaris_coordinator.client._send_command_with_retry.assert_not_called()


async def test_ui_target_follows_polled_state(master, polaris_coordinator):
    await master.async_set_temperature(temperature=23)
    polaris_coordinator.data.device.t_can = 23
    master._handle_coordinator_update()
    assert master.native_target_temperature == 23


async def test_shared_cloud_transport_accepts_cloud_reply(master, polaris_coordinator):
    polaris_coordinator._cloud = True
    polaris_coordinator.client._send_command_with_retry.return_value = {"ResCode": 0}
    await master.async_set_temperature(temperature=23)
    assert polaris_coordinator.client._send_command_with_retry.await_args.args[0]["t_can"] == 230
    polaris_coordinator.async_request_refresh.assert_awaited_once()
