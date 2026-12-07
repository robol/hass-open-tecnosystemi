"""Tests for sensor entities (Pico + Polaris)."""
from __future__ import annotations

from unittest.mock import MagicMock, PropertyMock

import pytest

from custom_components.open_pico.sensor import (
    async_setup_entry,
    PicoTemperatureSensor,
    PicoHumiditySensor,
    PicoAirQualitySensor,
    PicoTVOCSensor,
    PicoECO2Sensor,
    PolarisZoneTemperatureSensor,
    PolarisZoneHumiditySensor,
    PolarisZoneShutterSensor,
    PolarisOperatingModeSensor,
)
from custom_components.open_pico.const import DOMAIN, POLARIS_COOLING_MODES
from tests.conftest import make_polaris_zone


# ─── Pico sensors ────────────────────────────────────────────────────────────

class TestPicoTemperatureSensor:
    @pytest.fixture
    def sensor(self, pico_coordinator):
        return PicoTemperatureSensor(pico_coordinator, 0)

    def test_unique_id(self, sensor, pico_coordinator):
        assert sensor.unique_id == f"{DOMAIN}_temperature_{pico_coordinator.family_name}"

    def test_native_value_reads_room_value(self, sensor, pico_coordinator):
        # The live reading follows the airflow; the room value does not.
        pico_coordinator.data.sensors.temperature_celsius = 9.5
        pico_coordinator.data.parameters.room_temperature = 19.1
        assert sensor.native_value == 19.1

    def test_native_value_zero_degrees_is_a_reading(self, sensor, pico_coordinator):
        pico_coordinator.data.sensors.temperature_celsius = 9.5
        pico_coordinator.data.parameters.room_temperature = 0.0
        assert sensor.native_value == 0.0

    def test_native_value_falls_back_to_live_reading(self, sensor, pico_coordinator):
        pico_coordinator.data.sensors.temperature = 22.5
        pico_coordinator.data.sensors.temperature_celsius = 22.5
        pico_coordinator.data.parameters.room_temperature = None
        assert sensor.native_value == 22.5

    def test_native_value_no_parameters(self, sensor, pico_coordinator):
        pico_coordinator.data.parameters = None
        pico_coordinator.data.sensors.temperature_celsius = 22.5
        assert sensor.native_value == 22.5

    def test_native_value_no_data(self, sensor, pico_coordinator):
        pico_coordinator.data = None
        assert sensor.native_value is None

    def test_native_value_no_sensors(self, sensor, pico_coordinator):
        pico_coordinator.data.parameters = None
        pico_coordinator.data.sensors = None
        assert sensor.native_value is None


class TestPicoHumiditySensor:
    @pytest.fixture
    def sensor(self, pico_coordinator):
        return PicoHumiditySensor(pico_coordinator, 0)

    def test_unique_id(self, sensor, pico_coordinator):
        assert sensor.unique_id == f"{DOMAIN}_humidity_{pico_coordinator.family_name}"

    def test_native_value_reads_room_value(self, sensor, pico_coordinator):
        pico_coordinator.data.sensors.humidity_percent = 37.2
        pico_coordinator.data.parameters.room_humidity = 50.4
        assert sensor.native_value == 50.4

    def test_native_value_falls_back_to_live_reading(self, sensor, pico_coordinator):
        pico_coordinator.data.sensors.humidity = 55.0
        pico_coordinator.data.sensors.humidity_percent = 55.0
        pico_coordinator.data.parameters.room_humidity = None
        assert sensor.native_value == 55.0

    def test_native_value_no_parameters(self, sensor, pico_coordinator):
        pico_coordinator.data.parameters = None
        pico_coordinator.data.sensors.humidity_percent = 55.0
        assert sensor.native_value == 55.0

    def test_native_value_no_data(self, sensor, pico_coordinator):
        pico_coordinator.data = None
        assert sensor.native_value is None


class TestPicoAirQualitySensor:
    """The CO2 entity (its unique ID keeps the historical "air_quality" name)."""

    @pytest.fixture
    def sensor(self, pico_coordinator):
        return PicoAirQualitySensor(pico_coordinator, 0)

    def test_unique_id(self, sensor, pico_coordinator):
        assert sensor.unique_id == f"{DOMAIN}_air_quality_{pico_coordinator.family_name}"

    def test_native_value_reads_room_co2(self, sensor, pico_coordinator):
        # v_AirQ is an air quality index, not ppm: it must not be used.
        pico_coordinator.data.sensors.air_quality = 2
        pico_coordinator.data.parameters.room_co2 = 923
        assert sensor.native_value == 923

    def test_native_value_no_valid_reading(self, sensor, pico_coordinator):
        # No fallback: there is no other CO2 value in ppm.
        pico_coordinator.data.sensors.air_quality = 850
        pico_coordinator.data.parameters.room_co2 = None
        assert sensor.native_value is None

    def test_native_value_no_parameters(self, sensor, pico_coordinator):
        pico_coordinator.data.parameters = None
        assert sensor.native_value is None

    def test_native_value_no_data(self, sensor, pico_coordinator):
        pico_coordinator.data = None
        assert sensor.native_value is None


class TestPicoTVOCSensor:
    @pytest.fixture
    def sensor(self, pico_coordinator):
        return PicoTVOCSensor(pico_coordinator, 0)

    def test_unique_id(self, sensor, pico_coordinator):
        assert sensor.unique_id == f"{DOMAIN}_tvoc_{pico_coordinator.family_name}"

    def test_native_value(self, sensor, pico_coordinator):
        pico_coordinator.data.sensors.tvoc = 300
        assert sensor.native_value == 300

    @pytest.mark.parametrize("tvoc,expected_icon", [
        (100, "mdi:air-filter"),
        (220, "mdi:chemical-weapon"),
        (700, "mdi:alert-circle-outline"),
        (3000, "mdi:alert"),
        (6000, "mdi:alert-octagon"),
    ])
    def test_icon_thresholds(self, sensor, pico_coordinator, tvoc, expected_icon):
        pico_coordinator.data.sensors.tvoc = tvoc
        assert sensor.icon == expected_icon

    def test_icon_no_data(self, sensor, pico_coordinator):
        pico_coordinator.data = None
        assert sensor.icon == "mdi:chemical-weapon"


class TestPicoECO2Sensor:
    @pytest.fixture
    def sensor(self, pico_coordinator):
        return PicoECO2Sensor(pico_coordinator, 0)

    def test_unique_id(self, sensor, pico_coordinator):
        assert sensor.unique_id == f"{DOMAIN}_eco2_{pico_coordinator.family_name}"

    def test_native_value(self, sensor, pico_coordinator):
        pico_coordinator.data.sensors.eco2 = 700
        assert sensor.native_value == 700

    @pytest.mark.parametrize("eco2,expected_icon", [
        (400, "mdi:air-filter"),
        (800, "mdi:molecule-co2"),
        (1200, "mdi:alert-circle-outline"),
        (1700, "mdi:alert"),
        (2500, "mdi:alert-octagon"),
    ])
    def test_icon_thresholds(self, sensor, pico_coordinator, eco2, expected_icon):
        pico_coordinator.data.sensors.eco2 = eco2
        assert sensor.icon == expected_icon


# ─── Polaris sensors ─────────────────────────────────────────────────────────

class TestPolarisZoneTemperatureSensor:
    @pytest.fixture
    def sensor(self, polaris_coordinator):
        return PolarisZoneTemperatureSensor(polaris_coordinator, 1)

    def test_unique_id(self, sensor, polaris_coordinator):
        assert sensor.unique_id == f"polaris_{polaris_coordinator.serial}_zone_1_temp"

    def test_name_from_zone(self, sensor, polaris_coordinator):
        assert "Temperature" in sensor.name

    def test_native_value(self, sensor, polaris_coordinator):
        zone = polaris_coordinator.data.zones[0]
        zone.current_temp = 20.5
        assert sensor.native_value == 20.5

    def test_native_value_no_data(self, sensor, polaris_coordinator):
        polaris_coordinator.data = None
        assert sensor.native_value is None

    def test_available_false_when_zone_missing(self, sensor, polaris_coordinator):
        polaris_coordinator.data.zones = []
        assert sensor.available is False

    def test_device_info_has_identifiers(self, sensor, polaris_coordinator):
        info = sensor.device_info
        assert (DOMAIN, f"polaris_{polaris_coordinator.serial}") in info["identifiers"]


class TestPolarisZoneHumiditySensor:
    @pytest.fixture
    def sensor(self, polaris_coordinator):
        return PolarisZoneHumiditySensor(polaris_coordinator, 1)

    def test_unique_id(self, sensor, polaris_coordinator):
        assert sensor.unique_id == f"polaris_{polaris_coordinator.serial}_zone_1_humidity"

    def test_native_value(self, sensor, polaris_coordinator):
        zone = polaris_coordinator.data.zones[0]
        zone.humidity = 48.0
        assert sensor.native_value == 48.0

    def test_native_value_missing_zone(self, sensor, polaris_coordinator):
        polaris_coordinator.data.zones = []
        assert sensor.native_value is None


class TestPolarisOperatingModeSensor:
    @pytest.fixture
    def sensor(self, polaris_coordinator):
        return PolarisOperatingModeSensor(polaris_coordinator)

    def test_unique_id(self, sensor, polaris_coordinator):
        assert sensor.unique_id == f"polaris_{polaris_coordinator.serial}_operating_mode"

    def test_native_value_heating(self, sensor, polaris_coordinator):
        polaris_coordinator.data.device.operating_mode = 0
        assert sensor.native_value == "heating"

    def test_native_value_cooling(self, sensor, polaris_coordinator):
        polaris_coordinator.data.device.operating_mode = 1
        assert sensor.native_value == "cooling"

    def test_native_value_dehumidification(self, sensor, polaris_coordinator):
        polaris_coordinator.data.device.operating_mode = 2
        assert sensor.native_value == "dehumidification"

    def test_native_value_ventilation(self, sensor, polaris_coordinator):
        polaris_coordinator.data.device.operating_mode = 3
        assert sensor.native_value == "ventilation"

    def test_native_value_unknown(self, sensor, polaris_coordinator):
        polaris_coordinator.data.device.operating_mode = 99
        assert sensor.native_value == "unknown"

    def test_native_value_no_data(self, sensor, polaris_coordinator):
        polaris_coordinator.data = None
        assert sensor.native_value is None

    def test_extra_state_attributes(self, sensor, polaris_coordinator):
        attrs = sensor.extra_state_attributes
        assert "operating_mode_id" in attrs
        assert "is_cooling" in attrs
        assert "firmware" in attrs
        assert "serial" in attrs

    def test_device_info_sw_version(self, sensor, polaris_coordinator):
        info = sensor.device_info
        assert info["sw_version"] == polaris_coordinator.data.device.fw_ver


class TestPolarisZoneShutterSensor:
    @pytest.fixture
    def sensor(self, polaris_coordinator):
        return PolarisZoneShutterSensor(polaris_coordinator, 1)

    @pytest.mark.parametrize("raw,expected", [
        (0, 0), (1, 100 / 3), (2, 200 / 3), (3, 100),
        (16, 0), (17, 100 / 3), (18, 200 / 3), (19, 100),
        (32, 0), (33, 100 / 3), (34, 200 / 3), (35, 100),
        ("2", 200 / 3),
    ])
    def test_cloud_mapping_and_mode_flags(self, sensor, polaris_coordinator, raw, expected):
        # Cloud/status values work even before the zone-detail cache is filled.
        polaris_coordinator.data.zones[0].serranda = raw
        assert sensor.native_value == pytest.approx(expected)

    def test_reads_reported_position_from_latest_details(self, sensor, polaris_coordinator):
        polaris_coordinator.data.zones[0].serranda = 3
        polaris_coordinator._zone_details[1] = {"shu": 1, "shu_set": 2}
        assert sensor.native_value == pytest.approx(100 / 3)

        polaris_coordinator._zone_details[1] = {"shu": 0, "shu_set": 3}
        sensor._handle_coordinator_update()
        assert sensor.native_value == 0
        sensor.async_write_ha_state.assert_called_once()

    def test_mini_discovery_reads_ev_not_ev_set(self, sensor, polaris_coordinator):
        polaris_coordinator._zone_details[1] = {
            "shu": -1, "shu_set": -1, "EV": 2, "EV_set": 3,
        }
        assert sensor.native_value == pytest.approx(200 / 3)

    def test_stealth_uses_shu_instead_of_valve_ev(self, sensor, polaris_coordinator):
        polaris_coordinator._zone_details[1] = {
            "shu": 1, "shu_set": 3, "EV": 0, "EV_set": 0,
        }
        assert sensor.native_value == pytest.approx(100 / 3)

    @pytest.mark.parametrize("detail", [
        {"shu": -1, "EV": 2},  # EV alone can be a valve, including in cloud mode.
        {"shu": -1, "EV": 2, "EV_set": -1},
        {"shu": -1, "EV_set": 3},  # Never substitute the requested position.
        {"shu": -1, "EV": -1, "EV_set": 3},
        {"shu": -1, "EV": None, "EV_set": 3},
        {"shu": -1, "EV": 2, "EV_set": None},
    ])
    def test_absent_or_incomplete_damper_details(self, sensor, polaris_coordinator, detail):
        polaris_coordinator._zone_details[1] = detail
        assert sensor.native_value is None

    @pytest.mark.parametrize("raw", [-1, -2, None, "invalid", 4, 7, 15, 20])
    def test_missing_or_unsupported_position_is_unknown(self, sensor, polaris_coordinator, raw):
        polaris_coordinator.data.zones[0].serranda = raw
        assert sensor.native_value is None

    def test_details_can_arrive_after_sensor_creation(self, sensor, polaris_coordinator):
        polaris_coordinator.data.zones[0].serranda = -1
        assert sensor.native_value is None
        assert sensor.available

        polaris_coordinator._zone_details[1] = {"shu": 3, "shu_set": 0}
        assert sensor.native_value == 100

    @pytest.mark.parametrize("raw,icon", [
        (0, "mdi:valve-closed"), (1, "mdi:valve"),
        (3, "mdi:valve-open"), (-1, "mdi:valve"),
    ])
    def test_position_icons(self, sensor, polaris_coordinator, raw, icon):
        polaris_coordinator.data.zones[0].serranda = raw
        assert sensor.icon == icon

    def test_unavailable_without_data(self, sensor, polaris_coordinator):
        polaris_coordinator.data = None
        assert sensor.native_value is None
        assert not sensor.available

    def test_unavailable_when_zone_removed(self, sensor, polaris_coordinator):
        polaris_coordinator.data.zones = []
        assert sensor.native_value is None
        assert not sensor.available

    def test_unavailable_when_coordinator_update_failed(self, sensor, polaris_coordinator):
        polaris_coordinator.last_update_success = False
        assert not sensor.available

    def test_entity_identity_and_display(self, sensor, polaris_coordinator):
        assert sensor.unique_id == f"polaris_{polaris_coordinator.serial}_zone_1_shutter"
        assert sensor.translation_key == "polaris_shutter_position"
        assert sensor.translation_placeholders == {"zone": "Living Room"}
        assert sensor.native_unit_of_measurement == "%"
        assert sensor.suggested_display_precision == 0
        assert (DOMAIN, f"polaris_{polaris_coordinator.serial}") in sensor.device_info["identifiers"]


async def test_setup_creates_shutter_sensor_for_every_polaris_zone(
    mock_hass, polaris_config_entry, polaris_coordinator,
):
    # Create sensors before delayed zone details arrive, so users do not need
    # to reload the integration to discover their damper position sensors.
    mock_hass.data[DOMAIN] = {
        polaris_config_entry.entry_id: {"coordinator": polaris_coordinator},
    }
    add_entities = MagicMock()

    await async_setup_entry(mock_hass, polaris_config_entry, add_entities)

    entities = add_entities.call_args.args[0]
    shutters = [e for e in entities if isinstance(e, PolarisZoneShutterSensor)]
    assert {e.unique_id for e in shutters} == {
        f"polaris_{polaris_coordinator.serial}_zone_1_shutter",
        f"polaris_{polaris_coordinator.serial}_zone_2_shutter",
    }
    assert len(entities) == 7  # Operating mode, plus temperature/humidity/shutter per zone.
