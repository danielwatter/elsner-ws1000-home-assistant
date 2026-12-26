"""Verify compatibility with installations built before child device support."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, call, patch

from custom_components.elsner_ws1000 import migration
from custom_components.elsner_ws1000.const import DOMAIN


class TestMigration(TestCase):
    def setUp(self):
        self.entry = SimpleNamespace(entry_id="old", data={"host": "test.invalid"})
        self.hass = Mock()

    def test_scoped_cleanup_preserves_current_entities(self):
        ids = [
            "old_binary_rain_alarm",
            "old_button_100_short_up",
            "old_button_100_short_down",
            "old_sensor_illuminance",
            "old_group_cover_20",
            "old_group_cover_19",
            "old_group_cover_0",
            "old_binary_100_rain_alarm",
            "old_group_cover_invalid",
            "old_sensor_illuminance_dynamic",
            "old_cover_100",
        ]
        entities = [
            SimpleNamespace(unique_id=uid, entity_id=f"test.{uid}") for uid in ids
        ]
        registry = Mock()
        with (
            patch.object(migration.er, "async_get", return_value=registry),
            patch.object(
                migration.er, "async_entries_for_config_entry", return_value=entities
            ) as lookup,
        ):
            migration.cleanup_obsolete_entities(self.hass, self.entry)
        lookup.assert_called_once_with(registry, self.entry.entry_id)
        self.assertEqual(
            registry.async_remove.call_args_list,
            [call(f"test.{uid}") for uid in ids[:5]],
        )

    def test_old_identifiers_keep_drive_and_group_numbers(self):
        identifiers = [
            (DOMAIN, "old", 100),
            (DOMAIN, "old", "group", 19),
            (DOMAIN, "old", "group", 20),
            (DOMAIN, "old:drive:100"),
            (DOMAIN, "old:group:1"),
            (DOMAIN, "other", 101),
        ]
        devices = [
            SimpleNamespace(id=str(i), identifiers={key})
            for i, key in enumerate(identifiers)
        ]
        registry = Mock()
        with (
            patch.object(migration.dr, "async_get", return_value=registry),
            patch.object(
                migration.dr, "async_entries_for_config_entry", return_value=devices
            ) as lookup,
        ):
            migration.migrate_child_device_identifiers(self.hass, self.entry)
        lookup.assert_called_once_with(registry, self.entry.entry_id)
        self.assertEqual(
            registry.async_update_device.call_args_list,
            [
                call("0", new_identifiers={(DOMAIN, "old:drive:100")}),
                call("1", new_identifiers={(DOMAIN, "old:group:19")}),
            ],
        )
        registry.async_remove_device.assert_called_once_with("2")

    def test_reparent_only_groups_under_old_actuator_parent(self):
        children = [
            SimpleNamespace(id=key, identifiers={(DOMAIN, key)})
            for key in ["old:group:0", "old:drive:101", "other:group:0", "old:group:20"]
        ]
        registry = Mock()
        with (
            patch.object(migration.dr, "async_get", return_value=registry),
            patch.object(
                migration.dr, "async_entries_for_parent_device", return_value=children
            ) as lookup,
        ):
            migration.reparent_existing_group_children(self.hass, self.entry, "parent")
        lookup.assert_called_once_with(registry, "parent")
        registry.async_remove_device.assert_called_once_with("old:group:0")
