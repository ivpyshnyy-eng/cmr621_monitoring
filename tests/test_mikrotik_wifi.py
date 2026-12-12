"""Tests for the MikroTik wireless plugin of this repository."""

import importlib.util
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

PLUGIN_PATH = (
    Path(__file__).resolve().parents[1]
    / "bootstrap"
    / "plugins"
    / "check_mikrotik_wifi_cmr621.py"
)
SPEC = importlib.util.spec_from_file_location("check_mikrotik_wifi_cmr621", PLUGIN_PATH)
wifi = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wifi)

TABLE = wifi.CAPS_REMOTE_TABLE + ".1"


def walk_output(caps):
    """Build snmpwalk -On -Oq output for (row, name, state, address) tuples."""
    lines = []
    for row, name, state, address in caps:
        lines.append('{0}.{1}.{2} "{3}"'.format(TABLE, wifi.CAP_NAME_COLUMN, row, name))
        lines.append('{0}.{1}.{2} "{3}"'.format(TABLE, wifi.CAP_STATE_COLUMN, row, state))
        lines.append("{0}.{1}.{2} {3}".format(TABLE, wifi.CAP_ADDRESS_COLUMN, row, address))
    return "\n".join(lines) + "\n"


def run_plugin(argv, walk=None, walk_error=None, scalar=None):
    """Run main() with the SNMP calls replaced, return (exit code, output)."""

    def fake_run_snmp(command, timeout):
        if "snmpwalk" in command[0]:
            if walk_error:
                raise wifi.PluginError(walk_error)
            return walk or ""
        if scalar is None:
            return "No Such Object available on this agent at this OID\n"
        return "{0}\n".format(scalar)

    stdout = io.StringIO()
    with mock.patch.object(wifi, "run_snmp", side_effect=fake_run_snmp), \
            mock.patch.object(wifi, "snmp_tool", side_effect=lambda name: "/usr/bin/" + name), \
            mock.patch.object(sys, "argv", ["check"] + argv), \
            redirect_stdout(stdout):
        try:
            code = wifi.main()
        except wifi.PluginError as error:
            print("UNKNOWN - {0}".format(error))
            code = wifi.UNKNOWN
    return code, stdout.getvalue()


BASE = ["-H", "172.16.1.2", "-C", "public-ro"]
FOUR_CAPS = [
    (1, "cap-floor1", "Run", "172.16.0.1"),
    (2, "cap-floor2", "Run", "172.16.0.2"),
    (3, "cap-floor3", "Run", "172.16.0.3"),
    (4, "cap-floor1-kz", "Run", "172.16.0.4"),
]


class CapsModeTests(unittest.TestCase):
    def test_all_expected_caps_registered_is_ok(self):
        code, out = run_plugin(BASE + ["--mode", "caps", "--expected", "4"], walk=walk_output(FOUR_CAPS))
        self.assertEqual(code, wifi.OK)
        self.assertIn("4 CAPs registered, expected 4", out)
        self.assertIn("|caps=4;;4:", out)

    def test_missing_cap_is_critical(self):
        code, out = run_plugin(BASE + ["--mode", "caps", "--expected", "4"], walk=walk_output(FOUR_CAPS[:3]))
        self.assertEqual(code, wifi.CRITICAL)
        self.assertIn("3 CAPs registered", out)

    def test_without_running_states_the_state_is_not_judged(self):
        caps = FOUR_CAPS[:3] + [(4, "cap-floor1-kz", "Joining", "172.16.0.4")]
        code, _ = run_plugin(BASE + ["--mode", "caps", "--expected", "4"], walk=walk_output(caps))
        self.assertEqual(code, wifi.OK)

    def test_cap_in_other_state_is_critical_with_running_states(self):
        caps = FOUR_CAPS[:3] + [(4, "cap-floor1-kz", "Joining", "172.16.0.4")]
        code, out = run_plugin(
            BASE + ["--mode", "caps", "--expected", "4", "--running-states", "run"],
            walk=walk_output(caps))
        self.assertEqual(code, wifi.CRITICAL)
        self.assertIn("3 of 4 registered CAPs running", out)
        self.assertIn("cap-floor1-kz (Joining)", out)

    def test_running_states_compare_case_insensitively(self):
        code, _ = run_plugin(
            BASE + ["--mode", "caps", "--expected", "4", "--running-states", " RUN ,running"],
            walk=walk_output(FOUR_CAPS))
        self.assertEqual(code, wifi.OK)

    def test_empty_running_states_argument_counts_every_cap(self):
        code, _ = run_plugin(
            BASE + ["--mode", "caps", "--expected", "4", "--running-states="],
            walk=walk_output(FOUR_CAPS))
        self.assertEqual(code, wifi.OK)

    def test_failed_walk_falls_back_to_the_scalar(self):
        code, out = run_plugin(BASE + ["--mode", "caps", "--expected", "4"],
                               walk_error="Timeout", scalar=4)
        self.assertEqual(code, wifi.OK)
        self.assertIn("4 CAPs registered", out)

    def test_no_table_and_no_scalar_is_unknown(self):
        code, out = run_plugin(BASE + ["--mode", "caps", "--expected", "4"], walk="")
        self.assertEqual(code, wifi.UNKNOWN)
        self.assertIn("not populated", out)


class ClientsModeTests(unittest.TestCase):
    def test_clients_below_minimum_is_warning(self):
        code, out = run_plugin(BASE + ["--mode", "clients", "--min-clients", "2"], scalar=1)
        self.assertEqual(code, wifi.WARNING)
        self.assertIn("|clients=1;2:", out)

    def test_missing_object_is_unknown(self):
        code, _ = run_plugin(BASE + ["--mode", "clients"])
        self.assertEqual(code, wifi.UNKNOWN)


class ArgumentTests(unittest.TestCase):
    def test_invalid_address_is_unknown(self):
        code, _ = run_plugin(["-H", "-Dall", "-C", "x", "--mode", "caps"])
        self.assertEqual(code, wifi.UNKNOWN)

    def test_invalid_mode_is_unknown(self):
        code, _ = run_plugin(BASE + ["--mode", "other"])
        self.assertEqual(code, wifi.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
