"""Tests for the shared device info."""

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.inpost.const import DOMAIN
from custom_components.inpost.device import build_device_info


def test_account_details_stay_out_of_the_device_name():
    entry = MockConfigEntry(
        domain=DOMAIN, title="600123456", data={"phone": "600123456"}
    )
    assert build_device_info(entry)["name"] == "InPost account"


def test_tracking_hub_keeps_its_name():
    entry = MockConfigEntry(
        domain=DOMAIN, title="InPost (PL tracking)", data={"country": "PL"}
    )
    assert build_device_info(entry)["name"] == "InPost (InPost (PL tracking))"
