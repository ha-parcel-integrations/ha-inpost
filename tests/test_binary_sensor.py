"""Tests for the pickup-point binary sensor platform (one sensor per point)."""

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.inpost.binary_sensor import (
    InPostPickupPointSensor,
    _address,
    _pickup_point_unique_id,
    awaiting_by_pickup_point,
)
from custom_components.inpost.const import (
    CONF_AUTH_TOKEN,
    CONF_PHONE,
    CONF_REFRESH_TOKEN,
    CONF_SHOW_PICKUP_POINT_ENTITIES,
    DOMAIN,
    PICKUP_POINT_UNIQUE_ID,
    ParcelStatus,
)

from .payloads import ACTIVE_CODE, in_transit_sample, ready_sample

PHONE = "600123456"
GET = "custom_components.inpost.account.client.InPostApiClient.async_get_parcels"


def _parcel(
    barcode: str = "A",
    status: ParcelStatus = ParcelStatus.AT_PICKUP_POINT,
    pickup: bool = True,
    pickup_point: str | None = "ABC01N",
) -> dict:
    return {
        "barcode": barcode,
        "status": status,
        "pickup": pickup,
        "pickup_point": pickup_point,
    }


def _coordinator(data: list[dict] | None) -> MagicMock:
    coordinator = MagicMock()
    coordinator.data = data
    return coordinator


def _entry(entry_id: str = "e1") -> MagicMock:
    entry = MagicMock()
    entry.entry_id = entry_id
    return entry


# --- grouping ---------------------------------------------------------------


def test_awaiting_by_pickup_point_keeps_only_parcels_waiting_inside():
    data = [
        _parcel("A", pickup_point="abc01n"),
        _parcel("B", pickup_point="ABC01N"),
        _parcel("C", status=ParcelStatus.OUT_FOR_DELIVERY),
        # A failed home delivery rerouted to a point has no pickup route flag,
        # and still counts: membership is the status alone, as in the suite.
        _parcel("D", pickup=False),
        _parcel("E", pickup_point=None),
        _parcel("F", pickup_point="   "),
    ]

    grouped = awaiting_by_pickup_point(data)

    assert set(grouped) == {"ABC01N"}
    assert [parcel["barcode"] for parcel in grouped["ABC01N"]] == ["A", "B", "D"]


def test_awaiting_by_pickup_point_handles_missing_data():
    assert awaiting_by_pickup_point(None) == {}
    assert awaiting_by_pickup_point([]) == {}


def test_pickup_point_unique_id_is_lowercase_and_namespaced():
    assert _pickup_point_unique_id("e1", "ABC01N") == "e1_parcel_at_pickup_point_abc01n"


# --- address ----------------------------------------------------------------


def test_address_joins_street_building_and_city():
    point = {
        "addressDetails": {
            "street": "Floriańska",
            "buildingNumber": "12",
            "postCode": "31-019",
            "city": "Kraków",
        }
    }

    assert _address(point) == "Floriańska 12, 31-019 Kraków"


def test_address_tolerates_missing_parts():
    assert _address({}) == ""
    assert _address({"addressDetails": {"city": "Kraków"}}) == "Kraków"


# --- entity -----------------------------------------------------------------


def test_sensor_follows_the_parcels_inside():
    parcel = _parcel(
        "A",
        pickup_point="ABC01N",
    )
    parcel["raw"] = {
        "pickUpPoint": {
            "name": "ABC01N",
            "locationDescription": "Przy sklepie",
            "addressDetails": {"street": "Kwiatowa", "city": "Kraków"},
        }
    }
    sensor = InPostPickupPointSensor(_coordinator([parcel]), _entry(), "ABC01N")

    assert sensor.is_on is True
    # Occupancy is the closest device class: on while something of yours waits
    # there, off once the point is empty.
    assert sensor.device_class is BinarySensorDeviceClass.OCCUPANCY
    assert sensor.extra_state_attributes == {
        "pickup_point": "ABC01N",
        "count": 1,
        "parcels": ["A"],
        "address": "Kwiatowa, Kraków",
        "location_description": "Przy sklepie",
    }
    # Barcodes are not history: the recorder is told to drop them.
    assert "parcels" in sensor._unrecorded_attributes


def test_sensor_is_off_without_parcels():
    sensor = InPostPickupPointSensor(_coordinator([]), _entry(), "ABC01N")

    assert sensor.is_on is False
    # A point described only by its code has no address line to offer, and an
    # explicit null in the attributes is noise for templates.
    assert sensor.extra_state_attributes == {
        "pickup_point": "ABC01N",
        "count": 0,
        "parcels": [],
    }


# --- platform setup ---------------------------------------------------------


def _config_entry(**options) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title=PHONE,
        unique_id=PHONE,
        data={CONF_PHONE: PHONE, CONF_AUTH_TOKEN: "acc", CONF_REFRESH_TOKEN: "ref"},
        options=options,
    )


async def _setup(hass, parcels: list[dict], **options) -> MockConfigEntry:
    entry = _config_entry(**options)
    entry.add_to_hass(hass)
    with patch(GET, new=AsyncMock(return_value=parcels)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


def _sensors(hass, entry: MockConfigEntry) -> dict[str, er.RegistryEntry]:
    registry = er.async_get(hass)
    return {
        registry_entry.unique_id: registry_entry
        for registry_entry in er.async_entries_for_config_entry(
            registry, entry.entry_id
        )
        if registry_entry.domain == "binary_sensor"
    }


async def test_sensor_created_for_a_pickup_point_holding_a_parcel(hass):
    entry = await _setup(hass, [ready_sample()], show_pickup_point_entities=True)

    sensors = _sensors(hass, entry)
    assert set(sensors) == {f"{entry.entry_id}_{PICKUP_POINT_UNIQUE_ID}_kra010"}

    state = hass.states.get(sensors[next(iter(sensors))].entity_id)
    assert state is not None
    assert state.state == "on"
    assert state.attributes["count"] == 1
    assert state.attributes["pickup_point"] == "KRA010"


async def test_no_sensor_without_the_option(hass):
    entry = await _setup(hass, [ready_sample()])

    assert _sensors(hass, entry) == {}
    assert not [
        state
        for state in hass.states.async_all("binary_sensor")
        if "parcel_in" in state.entity_id
    ]


async def test_sensor_appears_when_a_parcel_reaches_the_locker_later(hass):
    entry = await _setup(hass, [in_transit_sample()], show_pickup_point_entities=True)
    assert _sensors(hass, entry) == {}

    entry.runtime_data.coordinator.async_set_updated_data([_normalized_ready()])
    await hass.async_block_till_done()

    assert len(_sensors(hass, entry)) == 1


async def test_sensor_turns_off_once_the_parcel_is_collected(hass):
    entry = await _setup(hass, [ready_sample()], show_pickup_point_entities=True)
    unique_id = next(iter(_sensors(hass, entry)))
    entity_id = _sensors(hass, entry)[unique_id].entity_id
    assert hass.states.get(entity_id).state == "on"

    entry.runtime_data.coordinator.async_set_updated_data([])
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == "off"
    assert hass.states.get(entity_id).attributes["count"] == 0


async def test_disabling_the_option_prunes_existing_sensors(hass):
    entry = _config_entry(show_pickup_point_entities=True)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "binary_sensor",
        DOMAIN,
        f"{entry.entry_id}_{PICKUP_POINT_UNIQUE_ID}_kra010",
        config_entry=entry,
    )

    with patch(GET, new=AsyncMock(return_value=[ready_sample()])):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        hass.config_entries.async_update_entry(
            entry, options={CONF_SHOW_PICKUP_POINT_ENTITIES: False}
        )
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

    assert _sensors(hass, entry) == {}


async def test_enabling_the_option_after_startup_adds_the_sensor(hass):
    """Turning the option on must work on the next poll, without a reload."""
    entry = await _setup(hass, [in_transit_sample()])
    assert _sensors(hass, entry) == {}

    hass.config_entries.async_update_entry(
        entry, options={CONF_SHOW_PICKUP_POINT_ENTITIES: True}
    )
    entry.runtime_data.coordinator.async_set_updated_data([_normalized_ready()])
    await hass.async_block_till_done()

    sensors = _sensors(hass, entry)
    assert set(sensors) == {f"{entry.entry_id}_{PICKUP_POINT_UNIQUE_ID}_kra010"}
    state = hass.states.get(next(iter(sensors.values())).entity_id)
    assert state is not None
    assert state.state == "on"


async def test_disabling_the_option_at_runtime_removes_the_sensor(hass):
    """Turning the option off retracts the sensors at the next poll."""
    entry = await _setup(hass, [ready_sample()], show_pickup_point_entities=True)
    sensors = _sensors(hass, entry)
    assert len(sensors) == 1
    entity_id = next(iter(sensors.values())).entity_id
    assert hass.states.get(entity_id) is not None

    hass.config_entries.async_update_entry(
        entry, options={CONF_SHOW_PICKUP_POINT_ENTITIES: False}
    )
    entry.runtime_data.coordinator.async_set_updated_data([_normalized_ready()])
    await hass.async_block_till_done()

    assert _sensors(hass, entry) == {}
    # The state must be gone as well, not left as an unavailable placeholder.
    assert hass.states.get(entity_id) is None

    # And switching it back on recreates the sensor instead of tripping over a
    # leftover registry unique_id.
    hass.config_entries.async_update_entry(
        entry, options={CONF_SHOW_PICKUP_POINT_ENTITIES: True}
    )
    entry.runtime_data.coordinator.async_set_updated_data([_normalized_ready()])
    await hass.async_block_till_done()

    again = _sensors(hass, entry)
    assert len(again) == 1
    state = hass.states.get(next(iter(again.values())).entity_id)
    assert state is not None
    assert state.state == "on"


def _normalized_ready() -> dict:
    """Return the coordinator-side shape of a parcel waiting in a locker.

    The payload fixtures above mirror InPost's raw API response; the platform
    reads the normalised parcel dict, so the refresh test builds that directly.
    """
    return {
        "barcode": ACTIVE_CODE,
        "status": ParcelStatus.AT_PICKUP_POINT,
        "pickup": True,
        "pickup_point": "KRA010",
    }


async def test_sensor_revives_after_a_restart_without_parcels(hass):
    """A known point must come back as ``off``, not as an unavailable orphan.

    The registry entry survives a restart, but ``async_setup_entry`` used to add
    a sensor only for points holding a parcel at that moment, so a point that
    emptied while Home Assistant was down came back as a restored placeholder.
    """
    entry = _config_entry(show_pickup_point_entities=True)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry_entry = registry.async_get_or_create(
        "binary_sensor",
        DOMAIN,
        f"{entry.entry_id}_{PICKUP_POINT_UNIQUE_ID}_kra010",
        config_entry=entry,
    )

    with patch(GET, new=AsyncMock(return_value=[])):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    state = hass.states.get(registry_entry.entity_id)
    assert state is not None
    assert state.state == "off"
    assert state.attributes["count"] == 0
    assert state.attributes["pickup_point"] == "KRA010"
    assert not state.attributes.get("restored")


async def test_sensor_of_a_disabled_registry_entry_is_left_alone(hass):
    """A registry entry the user disabled is not re-added at setup."""
    entry = _config_entry(show_pickup_point_entities=True)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry_entry = registry.async_get_or_create(
        "binary_sensor",
        DOMAIN,
        f"{entry.entry_id}_{PICKUP_POINT_UNIQUE_ID}_kra010",
        config_entry=entry,
    )
    registry.async_update_entity(
        registry_entry.entity_id, disabled_by=er.RegistryEntryDisabler.USER
    )

    with patch(GET, new=AsyncMock(return_value=[ready_sample()])):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert hass.states.get(registry_entry.entity_id) is None
