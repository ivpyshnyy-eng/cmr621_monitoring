"""Tests for the Cisco default route plugin of this repository."""

import importlib.util
import io
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

PLUGIN_PATH = (
    Path(__file__).resolve().parents[1]
    / "bootstrap"
    / "plugins"
    / "check_cisco_default_route_cmr621.py"
)
SPEC = importlib.util.spec_from_file_location("check_cisco_default_route_cmr621", PLUGIN_PATH)
route_plugin = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(route_plugin)

ROUTE_TABLE_OUTPUT = "\n".join([
    ".1.3.6.1.2.1.4.21.1.1.0.0.0.0 0.0.0.0",
    ".1.3.6.1.2.1.4.21.1.1.10.5.5.0 10.5.5.0",
    ".1.3.6.1.2.1.4.21.1.2.0.0.0.0 1",
    ".1.3.6.1.2.1.4.21.1.2.10.5.5.0 1",
    ".1.3.6.1.2.1.4.21.1.7.0.0.0.0 10.5.5.1",
    ".1.3.6.1.2.1.4.21.1.7.10.5.5.0 0.0.0.0",
    ".1.3.6.1.2.1.4.21.1.8.0.0.0.0 4",
    ".1.3.6.1.2.1.4.21.1.8.10.5.5.0 3",
    ".1.3.6.1.2.1.4.21.1.9.0.0.0.0 3",
    ".1.3.6.1.2.1.4.21.1.9.10.5.5.0 2",
])

INTERFACE_OUTPUT = "\n".join([
    ".1.3.6.1.2.1.2.2.1.2.1 GigabitEthernet0/0/0",
    ".1.3.6.1.2.1.2.2.1.8.1 1",
])


def route(**overrides):
    """Build one default route as read_default_route returns it."""
    value = {
        "index": "0.0.0.0",
        "destination": "0.0.0.0",
        "next_hop": "10.5.5.1",
        "if_index": 1,
        "type": route_plugin.ROUTE_INDIRECT,
        "protocol": 3,
        "if_name": "GigabitEthernet0/0/0",
        "if_status": route_plugin.IF_UP,
    }
    value.update(overrides)
    return value


class ParseTests(unittest.TestCase):
    def test_parse_table_keeps_the_dotted_index(self):
        table = route_plugin.parse_table(ROUTE_TABLE_OUTPUT)
        self.assertEqual(
            table["1.3.6.1.2.1.4.21.1.1.0.0.0.0"], "0.0.0.0")

    def test_table_column_selects_one_column(self):
        table = route_plugin.parse_table(ROUTE_TABLE_OUTPUT)
        destinations = route_plugin.table_column(table, route_plugin.IP_ROUTE_DEST)
        self.assertEqual(destinations["0.0.0.0"], "0.0.0.0")
        self.assertEqual(destinations["10.5.5.0"], "10.5.5.0")

    def test_find_default_route_skips_the_connected_route(self):
        table = route_plugin.parse_table(ROUTE_TABLE_OUTPUT)
        destinations = route_plugin.table_column(table, route_plugin.IP_ROUTE_DEST)
        self.assertEqual(route_plugin.find_default_route(destinations), "0.0.0.0")

    def test_no_default_route_returns_none(self):
        self.assertIsNone(route_plugin.find_default_route({"10.5.5.0": "10.5.5.0"}))

    def test_parse_ip_strips_the_type_prefix_and_quotes(self):
        self.assertEqual(route_plugin.parse_ip("10.5.5.1"), "10.5.5.1")
        self.assertEqual(route_plugin.parse_ip("IpAddress: 10.5.5.1"), "10.5.5.1")
        self.assertEqual(route_plugin.parse_ip('"10.5.5.1"'), "10.5.5.1")

    def test_non_numeric_integer_rows_are_skipped(self):
        self.assertEqual(route_plugin.parse_integer("4"), 4)
        self.assertEqual(route_plugin.parse_integer("INTEGER: 4"), 4)
        self.assertIsNone(route_plugin.parse_integer("No Such Instance"))


class ReadDefaultRouteTests(unittest.TestCase):
    def read(self, walk_output, get_output):
        outputs = [walk_output, get_output]

        def fake_run(argv, timeout):
            return outputs.pop(0)

        with mock.patch.object(route_plugin, "run_snmp", side_effect=fake_run):
            with mock.patch.object(route_plugin, "snmp_tool", return_value="snmpwalk"):
                return route_plugin.read_default_route(
                    "10.7.0.101", "public", 5, time.monotonic() + 30)

    def test_default_route_row_is_reported_with_its_interface(self):
        value = self.read(ROUTE_TABLE_OUTPUT, INTERFACE_OUTPUT)
        self.assertEqual(value["index"], "0.0.0.0")
        self.assertEqual(value["next_hop"], "10.5.5.1")
        self.assertEqual(value["if_index"], 1)
        self.assertEqual(value["if_name"], "GigabitEthernet0/0/0")
        self.assertEqual(value["if_status"], route_plugin.IF_UP)
        self.assertEqual(value["type"], route_plugin.ROUTE_INDIRECT)
        self.assertEqual(value["protocol"], 3)

    def test_empty_table_means_no_default_route(self):
        value = self.read(
            "No Such Object available on this agent at this OID", "")
        self.assertIsNone(value)

    def test_route_without_an_if_index_keeps_the_other_fields(self):
        walk = "\n".join([
            ".1.3.6.1.2.1.4.21.1.1.0.0.0.0 0.0.0.0",
            ".1.3.6.1.2.1.4.21.1.7.0.0.0.0 10.5.5.1",
            ".1.3.6.1.2.1.4.21.1.8.0.0.0.0 4",
            ".1.3.6.1.2.1.4.21.1.9.0.0.0.0 3",
        ])
        value = self.read(walk, "")
        self.assertEqual(value["next_hop"], "10.5.5.1")
        self.assertIsNone(value["if_index"])
        self.assertIsNone(value["if_status"])


class EvaluateTests(unittest.TestCase):
    def test_default_route_with_an_up_interface_is_ok(self):
        value = route()
        state = route_plugin.evaluate(value)
        self.assertEqual(state, route_plugin.OK)
        self.assertEqual(
            route_plugin.summarize(value, state),
            "default route via 10.5.5.1 on GigabitEthernet0/0/0 (static, indirect)")
        self.assertEqual(
            route_plugin.performance_data(value),
            "default_routes=1 route_if_up=1")

    def test_no_default_route_is_critical(self):
        state = route_plugin.evaluate(None)
        self.assertEqual(state, route_plugin.CRITICAL)
        self.assertEqual(
            route_plugin.summarize(None, state),
            "no default route in ipRouteTable")
        self.assertEqual(
            route_plugin.performance_data(None),
            "default_routes=0 route_if_up=0")

    def test_invalid_route_is_critical(self):
        value = route(type=route_plugin.ROUTE_INVALID)
        state = route_plugin.evaluate(value)
        self.assertEqual(state, route_plugin.CRITICAL)
        self.assertEqual(
            route_plugin.summarize(value, state),
            "default route 10.5.5.1 on GigabitEthernet0/0/0 is invalid "
            "(hidden by the routing protocol)")

    def test_down_interface_is_critical(self):
        value = route(if_status=2)
        state = route_plugin.evaluate(value)
        self.assertEqual(state, route_plugin.CRITICAL)
        self.assertEqual(
            route_plugin.summarize(value, state),
            "default route via 10.5.5.1 on GigabitEthernet0/0/0 "
            "but the interface is down")

    def test_unknown_interface_state_is_unknown(self):
        value = route(if_status=route_plugin.IF_UNKNOWN)
        state = route_plugin.evaluate(value)
        self.assertEqual(state, route_plugin.UNKNOWN)
        self.assertEqual(
            route_plugin.summarize(value, state),
            "default route via 10.5.5.1 on GigabitEthernet0/0/0 "
            "but the interface state is unknown")

    def test_route_without_an_if_index_is_unknown(self):
        value = route(if_index=None, if_name=None, if_status=None)
        state = route_plugin.evaluate(value)
        self.assertEqual(state, route_plugin.UNKNOWN)
        self.assertEqual(
            route_plugin.summarize(value, state),
            "default route via 10.5.5.1 on no interface "
            "but the interface state is unknown")

    def test_indirect_route_without_a_next_hop_is_warning(self):
        value = route(next_hop="0.0.0.0")
        state = route_plugin.evaluate(value)
        self.assertEqual(state, route_plugin.WARNING)
        self.assertEqual(
            route_plugin.summarize(value, state),
            "default route on GigabitEthernet0/0/0 without a next hop "
            "(indirect route)")

    def test_direct_route_without_a_next_hop_is_ok(self):
        value = route(type=route_plugin.ROUTE_DIRECT, next_hop="0.0.0.0")
        self.assertEqual(route_plugin.evaluate(value), route_plugin.OK)

    def test_unknown_protocol_and_type_stay_readable(self):
        value = route(protocol=99, type=98)
        self.assertEqual(
            route_plugin.summarize(value, route_plugin.OK),
            "default route via 10.5.5.1 on GigabitEthernet0/0/0 "
            "(value 99, value 98)")

    def test_details_name_every_field(self):
        self.assertEqual(
            route_plugin.details(route()),
            ["0.0.0.0/0 via 10.5.5.1, GigabitEthernet0/0/0 (ifIndex 1), "
             "ifOperStatus up, proto static, type indirect"])
        self.assertEqual(route_plugin.details(None), [])


class MainTests(unittest.TestCase):
    def run_main(self, value, community="public"):
        argv = [
            "check_cisco_default_route_cmr621",
            "-H", "10.7.0.101",
            "-C", community,
        ]
        output = io.StringIO()
        with mock.patch.object(route_plugin, "read_default_route", return_value=value):
            with mock.patch.object(sys, "argv", argv):
                with redirect_stdout(output):
                    state = route_plugin.main()
        return state, output.getvalue()

    def test_ok_output(self):
        state, output = self.run_main(route())
        lines = output.splitlines()
        self.assertEqual(state, route_plugin.OK)
        self.assertEqual(
            lines[0],
            "OK - default route via 10.5.5.1 on GigabitEthernet0/0/0 "
            "(static, indirect) | default_routes=1 route_if_up=1")
        self.assertEqual(
            lines[1],
            "0.0.0.0/0 via 10.5.5.1, GigabitEthernet0/0/0 (ifIndex 1), "
            "ifOperStatus up, proto static, type indirect")

    def test_missing_route_output(self):
        state, output = self.run_main(None)
        self.assertEqual(state, route_plugin.CRITICAL)
        self.assertEqual(
            output.splitlines()[0],
            "CRITICAL - no default route in ipRouteTable "
            "| default_routes=0 route_if_up=0")

    def test_community_never_appears_in_the_output(self):
        _, output = self.run_main(route(), community="very-secret-community")
        self.assertNotIn("very-secret-community", output)


class SnmpErrorTests(unittest.TestCase):
    def test_error_message_never_contains_the_community(self):
        result = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="",
            stderr="Timeout: No Response from 10.7.0.101")
        with mock.patch.object(subprocess, "run", return_value=result):
            with self.assertRaises(route_plugin.PluginError) as raised:
                route_plugin.run_snmp(
                    ["snmpwalk", "-c", "very-secret-community", "10.7.0.101"],
                    5,
                )
        self.assertNotIn("very-secret-community", str(raised.exception))

    def test_error_message_redacts_a_community_printed_by_the_tool(self):
        result = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="",
            stderr="Bad community very-secret-community")
        with mock.patch.object(subprocess, "run", return_value=result):
            with self.assertRaises(route_plugin.PluginError) as raised:
                route_plugin.run_snmp(
                    ["snmpwalk", "-c", "very-secret-community", "10.7.0.101"],
                    5,
                )
        self.assertNotIn("very-secret-community", str(raised.exception))
        self.assertIn("***", str(raised.exception))


class ArgumentTests(unittest.TestCase):
    def test_an_address_that_starts_with_a_dash_is_rejected(self):
        argv = [
            "check_cisco_default_route_cmr621",
            "-H", "-oProxyCommand=x",
            "-C", "public",
        ]
        with mock.patch.object(sys, "argv", argv):
            with self.assertRaises(route_plugin.PluginError):
                route_plugin.main()

    def test_a_community_with_spaces_is_rejected(self):
        argv = [
            "check_cisco_default_route_cmr621",
            "-H", "10.7.0.101",
            "-C", "two words",
        ]
        with mock.patch.object(sys, "argv", argv):
            with self.assertRaises(route_plugin.PluginError):
                route_plugin.main()


if __name__ == "__main__":
    unittest.main()
