"""Binary sensor platform: one sensor per pickup point holding a parcel for you.

Each sensor is on while at least one parcel is waiting inside the point and off
once it has been collected, so the state mirrors InPost's own data: it reports,
it never controls, and there is nothing to switch by hand.

Entities are created on demand: the first time a pickup point appears with a
parcel awaiting pickup, its sensor is added; it then stays (state ``off``)
because removal and disabling are manual by design. Nothing here deletes an
entity except switching the option off, which is the one case where every
pickup-point sensor should disappear at once.

The option is read on every coordinator update, not only at setup: enabling it
in the options flow has to start creating sensors on the next poll without a
reload, and disabling it has to take them away again straight away.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import InPostConfigEntry
from .account.coordinator import InPostCoordinator
from .const import (
    CONF_SHOW_PICKUP_POINT_ENTITIES,
    DEFAULT_SHOW_PICKUP_POINT_ENTITIES,
    PICKUP_POINT_UNIQUE_ID,
    ParcelStatus,
)
from .device import ATTRIBUTION, build_device_info

# The coordinator already fans out to every entity; per-entity throttling adds
# nothing here.
PARALLEL_UPDATES = 0


def awaiting_by_pickup_point(
    parcels: list[dict[str, Any]] | None,
) -> dict[str, list[dict]]:
    """Group parcels awaiting pickup by their pickup-point code.

    Membership is the status alone, ``at_pickup_point``, the same rule the
    ``awaiting_pickup`` sensor follows: a failed home delivery rerouted to a
    point counts too. A parcel the user is *sending* never reaches that status,
    so it never lights a point up; the code itself is what names the sensor.
    """
    grouped: dict[str, list[dict]] = {}
    for parcel in parcels or []:
        if parcel.get("status") != ParcelStatus.AT_PICKUP_POINT:
            continue
        code = str(parcel.get("pickup_point") or "").strip().upper()
        if not code:
            continue
        grouped.setdefault(code, []).append(parcel)
    return grouped


def _pickup_point_unique_id(entry_id: str, code: str) -> str:
    """Return the registry unique id of one pickup-point sensor."""
    return f"{entry_id}_{PICKUP_POINT_UNIQUE_ID}_{code.lower()}"


def _address(point: dict[str, Any]) -> str:
    """Return a one-line street address of a pickup point, or an empty string."""
    details = point.get("addressDetails") or {}
    street = " ".join(
        part for part in (details.get("street"), details.get("buildingNumber")) if part
    )
    city_line = " ".join(
        part for part in (details.get("postCode"), details.get("city")) if part
    )
    return ", ".join(part for part in (street, city_line) if part)


def _prune_pickup_point_sensors(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove every pickup-point sensor of this entry from the entity registry."""
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_{PICKUP_POINT_UNIQUE_ID}_"
    for entity_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity_entry.domain == "binary_sensor" and entity_entry.unique_id.startswith(
            prefix
        ):
            registry.async_remove(entity_entry.entity_id)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InPostConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one sensor per pickup point, following the option at runtime."""
    coordinator = entry.runtime_data.coordinator

    # Codes that already have a sensor. Seeded from the registry (not from the
    # current data) because a registry entry outlives the process: a point that
    # emptied while Home Assistant was off comes back as an unavailable
    # placeholder, so the platform has to re-add its sensor and let it report
    # ``off`` again. An entry the user disabled is left out of ``known`` — it is
    # still in the registry, and re-adding it would collide with its own
    # unique_id.
    pickup_point_prefix = f"{entry.entry_id}_{PICKUP_POINT_UNIQUE_ID}_"
    registry_entries = [
        entity_entry
        for entity_entry in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        if entity_entry.domain == "binary_sensor"
        and entity_entry.unique_id.startswith(pickup_point_prefix)
    ]
    known: set[str] = {
        entity_entry.unique_id[len(pickup_point_prefix) :].upper()
        for entity_entry in registry_entries
        if not entity_entry.disabled
    }

    # Code -> live entity, so turning the option off at runtime can retract the
    # sensors immediately instead of leaving unavailable orphans until reload.
    entities: dict[str, InPostPickupPointSensor] = {}

    @callback
    def _enabled() -> bool:
        """Return whether the option is on right now.

        Read from the entry on every use: the options flow updates the entry in
        place, and the platform is not reloaded for it.
        """
        return bool(
            entry.options.get(
                CONF_SHOW_PICKUP_POINT_ENTITIES, DEFAULT_SHOW_PICKUP_POINT_ENTITIES
            )
        )

    def _add(codes: list[str]) -> None:
        """Create a sensor for every code that has none yet."""
        new = [InPostPickupPointSensor(coordinator, entry, code) for code in codes]
        known.update(codes)
        entities.update(zip(codes, new, strict=True))
        async_add_entities(new)

    async def _async_retract(
        entities_to_remove: list[InPostPickupPointSensor],
    ) -> None:
        """Drop the sensors and their registry entries, state first.

        ``async_remove`` without ``force_remove`` only writes an unavailable
        placeholder and leaves the registry entry alive, so a later re-enable
        would collide with its own unique_id.
        """
        registry = er.async_get(hass)
        for entity in entities_to_remove:
            entity_id = entity.entity_id
            await entity.async_remove(force_remove=True)
            if entity_id is not None:
                registry.async_remove(entity_id)

    if not _enabled():
        # Option off: make sure a previously created sensor does not linger as
        # an unavailable orphan after the integration is reloaded.
        _prune_pickup_point_sensors(hass, entry)
        known.clear()
    else:
        # Re-add every point the registry already knows, not only the ones
        # holding a parcel right now: the sensor stays (state ``off``) between
        # parcels, and without this it would come back unavailable after a
        # restart.
        _add(sorted(known | set(awaiting_by_pickup_point(coordinator.data))))

    @callback
    def _async_sync_pickup_points() -> None:
        """Follow both the parcel data and the option on every update."""
        if _enabled():
            codes = sorted(set(awaiting_by_pickup_point(coordinator.data)) - known)
            if codes:
                _add(codes)
            return
        # Option switched off while running: retract the sensors for real.
        known.clear()
        if not entities:
            return
        hass.async_create_task(_async_retract(list(entities.values())))
        entities.clear()

    entry.async_on_unload(coordinator.async_add_listener(_async_sync_pickup_points))


class InPostPickupPointSensor(CoordinatorEntity[InPostCoordinator], BinarySensorEntity):
    """A pickup point: on while at least one parcel waits there for collection."""

    _attr_has_entity_name = True
    _attr_translation_key = "parcel_at_pickup_point"
    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY
    _attr_attribution = ATTRIBUTION
    # ``parcels`` holds barcodes; state attributes go to the recorder by default
    # and one list per poll per sensor would grow the database for no history
    # value. The same exclusion is on every parcel sensor.
    _unrecorded_attributes = frozenset({"parcels"})

    def __init__(
        self,
        coordinator: InPostCoordinator,
        entry: ConfigEntry,
        pickup_point: str,
    ) -> None:
        """Initialize the sensor for one pickup-point code."""
        super().__init__(coordinator)
        self._entry = entry
        self._pickup_point = pickup_point
        self._attr_unique_id = _pickup_point_unique_id(entry.entry_id, pickup_point)
        self._attr_translation_placeholders = {"pickup_point": pickup_point}
        self._attr_device_info = build_device_info(entry)
        self._grouped_data: list[dict] | None = None
        self._grouped: list[dict] = []

    @property
    def _parcels(self) -> list[dict]:
        """Return the parcels currently waiting in this pickup point."""
        data = self.coordinator.data
        # One grouping pass per coordinator update: ``is_on`` and the
        # attributes are read separately on every state write.
        if data is not self._grouped_data:
            self._grouped_data = data
            self._grouped = awaiting_by_pickup_point(data).get(self._pickup_point, [])
        return self._grouped

    @property
    def is_on(self) -> bool:
        """Return True while a parcel is inside, False once it is collected."""
        return bool(self._parcels)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return which parcels are inside and where the pickup point is."""
        parcels = self._parcels
        point = (
            ((parcels[0].get("raw") or {}).get("pickUpPoint") or {}) if parcels else {}
        )
        attributes: dict[str, Any] = {
            "pickup_point": self._pickup_point,
            "count": len(parcels),
            "parcels": [parcel.get("barcode") for parcel in parcels],
        }
        # A pickup point the account describes only by code has neither; an
        # explicit null in the attributes is noise for templates.
        if address := _address(point):
            attributes["address"] = address
        if location_description := point.get("locationDescription"):
            attributes["location_description"] = location_description
        return attributes
