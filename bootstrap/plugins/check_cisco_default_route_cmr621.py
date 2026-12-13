#!/usr/bin/env python3
"""Default route of a Cisco router through the standard ipRouteTable.

Usage:
    check_cisco_default_route_cmr621.py -H <address> -C <community>
        [--timeout 5] [--deadline 30]

The plugin walks the ipRouteTable of IP-MIB and looks for the row of the
destination 0.0.0.0. It reads the next hop, the route type and the protocol of
that row from the same table, and then the operational state of the interface
the route points to from IF-MIB.

    OK        the default route is present and its interface is up
    WARNING   the default route is indirect but carries no next hop
    CRITICAL  there is no default route, the route is marked invalid, or the
              interface it points to is not up
    UNKNOWN   the SNMP request failed, or the operational state of the
              interface is unknown

The route is not probed with ICMP: the monitoring server does not have to reach
the next hop of the router. The reachability of the next hop is judged from the
operational state of the interface the route uses, and the camouflage
(ipRouteType invalid) that a routing protocol uses while it withdraws a route.

The check is stateless. The grace period of a convergence comes from the check
attempts: three attempts one minute apart, so a route that disappears for less
than two minutes is not reported. All SNMP requests share one deadline that
stays below the service check timeout of the core.
"""

import argparse
import re
import shutil
import subprocess
import sys
import time

OK, WARNING, CRITICAL, UNKNOWN = 0, 1, 2, 3
STATE_NAMES = {OK: "OK", WARNING: "WARNING", CRITICAL: "CRITICAL", UNKNOWN: "UNKNOWN"}

# IP-MIB ipRouteTable, one walk covers the four columns used by the check
IP_ROUTE_TABLE = ".1.3.6.1.2.1.4.21.1"
IP_ROUTE_DEST = IP_ROUTE_TABLE + ".1"
IP_ROUTE_IFINDEX = IP_ROUTE_TABLE + ".2"
IP_ROUTE_NEXTHOP = IP_ROUTE_TABLE + ".7"
IP_ROUTE_TYPE = IP_ROUTE_TABLE + ".8"
IP_ROUTE_PROTO = IP_ROUTE_TABLE + ".9"
# IF-MIB, read for the one interface the route points to
IF_DESCR = ".1.3.6.1.2.1.2.2.1.2"
IF_OPER_STATUS = ".1.3.6.1.2.1.2.2.1.8"

DEFAULT_DESTINATION = "0.0.0.0"
NO_NEXT_HOP = "0.0.0.0"

ROUTE_DIRECT = 3
ROUTE_INDIRECT = 4
ROUTE_INVALID = 2

IF_UP = 1
IF_UNKNOWN = 4

ROUTE_TYPES = {
    1: "other",
    2: "invalid",
    3: "direct",
    4: "indirect",
}

ROUTE_PROTOCOLS = {
    1: "other",
    2: "local",
    3: "static",
    4: "icmp",
    5: "egp",
    6: "ggp",
    7: "hello",
    8: "rip",
    9: "is-is",
    10: "es-is",
    11: "igrp",
    12: "bbn",
    13: "ospf",
    14: "bgp",
    15: "idpr",
    16: "eigrp",
    17: "dvmrp",
}

IF_STATUSES = {
    1: "up",
    2: "down",
    3: "testing",
    4: "unknown",
    5: "dormant",
    6: "not present",
    7: "lower layer down",
}

# Whitelists for the values that reach the command line
# The first character is never "-", so the address cannot become an option
ADDRESS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.:-]{0,252}$")
COMMUNITY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class PluginError(Exception):
    """An error that ends the check with UNKNOWN."""


class PluginArgumentParser(argparse.ArgumentParser):
    """An argument error ends with UNKNOWN instead of the argparse exit code 2."""

    def error(self, message):
        raise PluginError("invalid arguments: {0}".format(message))


def snmp_tool(name):
    """Return the absolute path of a net-snmp tool or fail."""
    path = shutil.which(name)
    if not path:
        raise PluginError("{0} is not installed on the monitoring server".format(name))
    return path


def run_snmp(argv, timeout):
    """Run a net-snmp tool without a shell and return its standard output."""
    try:
        result = subprocess.run(
            argv, shell=False, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        raise PluginError("SNMP request timed out")
    if result.returncode != 0:
        # The community is part of argv, never echo argv into the output
        lines = (result.stderr or result.stdout).strip().splitlines()
        message = lines[0] if lines else "no output"
        for position, argument in enumerate(argv[:-1]):
            if argument == "-c":
                message = message.replace(argv[position + 1], "***")
        raise PluginError("SNMP request failed: {0}".format(message))
    return result.stdout


def request_timeout(timeout, deadline):
    """Return the timeout of one request, bounded by the deadline of the check."""
    left = deadline - time.monotonic()
    if left < 1:
        raise PluginError("the check deadline expired before the SNMP request")
    return min(timeout, left)


def snmp_options():
    """Return the output options shared by the walks and the gets of the check."""
    return ["-v2c", "-On", "-Oq", "-Oe", "-t", "2", "-r", "1"]


def parse_table(output):
    """Return the walk as a dict of the OID without a leading dot to its value."""
    values = {}
    for line in output.splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        oid, value = parts
        oid = oid.lstrip(".")
        if not oid:
            continue
        value = value.strip()
        # -Oq prints "OID value", without the "= " of the default format
        if value.startswith("= "):
            value = value[2:]
        values[oid] = value
    return values


def table_column(table, base_oid):
    """Return one column of a walked table as a dict of row index to raw value."""
    prefix = base_oid.lstrip(".") + "."
    column = {}
    for oid, value in table.items():
        if not oid.startswith(prefix):
            continue
        index = oid[len(prefix):]
        if index:
            column[index] = value
    return column


def clean_string(value):
    """Drop the surrounding quotes that snmpwalk puts around string values."""
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return value[1:-1]
    return value


def parse_integer(value):
    """Return an integer column value, or None when the value is not numeric."""
    text = value.strip()
    if text.startswith("INTEGER:"):
        text = text.split(":", 1)[1].strip()
    if not text.lstrip("-").isdigit():
        return None
    return int(text)


def parse_ip(value):
    """Return an IpAddress value without the type prefix, or None."""
    text = clean_string(value.strip())
    if text.lower().startswith("ipaddress:"):
        text = text.split(":", 1)[1].strip()
    return text


def find_default_route(destinations):
    """Return the row index of the default destination, or None."""
    for index, raw in destinations.items():
        if parse_ip(raw) == DEFAULT_DESTINATION:
            return index
    return None


def read_default_route(address, community, timeout, deadline):
    """Return the default route of the device, or None when there is none."""
    table = parse_table(
        run_snmp(
            [snmp_tool("snmpwalk")] + snmp_options() + ["-c", community, address, IP_ROUTE_TABLE],
            request_timeout(timeout, deadline),
        )
    )
    destinations = table_column(table, IP_ROUTE_DEST)
    index = find_default_route(destinations)
    if index is None:
        return None

    next_hops = table_column(table, IP_ROUTE_NEXTHOP)
    if_indices = table_column(table, IP_ROUTE_IFINDEX)
    types = table_column(table, IP_ROUTE_TYPE)
    protocols = table_column(table, IP_ROUTE_PROTO)

    if_index = parse_integer(if_indices.get(index, ""))
    route = {
        "index": index,
        "destination": parse_ip(destinations[index]),
        "next_hop": parse_ip(next_hops.get(index, "")) or "",
        "if_index": if_index,
        "type": parse_integer(types.get(index, "")),
        "protocol": parse_integer(protocols.get(index, "")),
        "if_name": None,
        "if_status": None,
    }
    # A route without an ifIndex is a black hole; the state of the interface
    # is then the only usable evidence and it is missing, which is a coverage
    # gap, not a down route.
    if if_index is None:
        return route

    interfaces = parse_table(
        run_snmp(
            [snmp_tool("snmpget")] + snmp_options()
            + ["-c", community, address,
               "{0}.{1}".format(IF_DESCR, if_index),
               "{0}.{1}".format(IF_OPER_STATUS, if_index)],
            request_timeout(timeout, deadline),
        )
    )
    route["if_name"] = clean_string(
        interfaces.get(IF_DESCR.lstrip(".") + "." + str(if_index), "")
    ) or None
    route["if_status"] = parse_integer(
        interfaces.get(IF_OPER_STATUS.lstrip(".") + "." + str(if_index), "")
    )
    return route


def name_of(table, value):
    """Return the name of a named integer, or a readable fallback."""
    if value is None:
        return "unknown"
    return table.get(value, "value {0}".format(value))


def interface_name(route):
    """Return the name of the interface the route points to, or a readable fallback."""
    if route["if_name"]:
        return route["if_name"]
    if route["if_index"] is not None:
        return "ifIndex {0}".format(route["if_index"])
    return "no interface"


def route_target(route):
    """Return the next hop and the interface of the route in one phrase."""
    target = route["next_hop"] or "no next hop"
    return "{0} on {1}".format(target, interface_name(route))


def evaluate(route):
    """Return the overall state of the default route."""
    if route is None:
        return CRITICAL
    if route["type"] == ROUTE_INVALID:
        return CRITICAL
    if route["if_index"] is None:
        return UNKNOWN
    if route["if_status"] == IF_UNKNOWN or route["if_status"] is None:
        return UNKNOWN
    if route["if_status"] != IF_UP:
        return CRITICAL
    if route["type"] == ROUTE_INDIRECT and not route["next_hop"].strip():
        return WARNING
    if route["type"] == ROUTE_INDIRECT and route["next_hop"] == NO_NEXT_HOP:
        return WARNING
    return OK


def summarize(route, state):
    """Return the one line summary of the check result."""
    if route is None:
        return "no default route in ipRouteTable"
    if state == CRITICAL and route["type"] == ROUTE_INVALID:
        return "default route {0} is invalid (hidden by the routing protocol)".format(
            route_target(route))
    if state == CRITICAL:
        return "default route via {0} but the interface is {1}".format(
            route_target(route),
            name_of(IF_STATUSES, route["if_status"]),
        )
    if state == UNKNOWN:
        return "default route via {0} but the interface state is {1}".format(
            route_target(route),
            name_of(IF_STATUSES, route["if_status"]),
        )
    if state == WARNING:
        return "default route on {0} without a next hop (indirect route)".format(
            interface_name(route))
    return "default route via {0} ({1}, {2})".format(
        route_target(route),
        name_of(ROUTE_PROTOCOLS, route["protocol"]),
        name_of(ROUTE_TYPES, route["type"]),
    )


def performance_data(route):
    """Return the performance data of the default route."""
    routes = 0 if route is None else 1
    interface_up = 0
    if route is not None and route["if_status"] == IF_UP:
        interface_up = 1
    return "default_routes={0} route_if_up={1}".format(routes, interface_up)


def details(route):
    """Return one detail line with the fields the summary does not carry."""
    if route is None:
        return []
    line = "{0}/0 via {1}, {2}".format(
        route["destination"],
        route["next_hop"] or "no next hop",
        interface_name(route),
    )
    if route["if_index"] is not None:
        line += " (ifIndex {0})".format(route["if_index"])
    line += ", ifOperStatus {0}".format(name_of(IF_STATUSES, route["if_status"]))
    line += ", proto {0}".format(name_of(ROUTE_PROTOCOLS, route["protocol"]))
    line += ", type {0}".format(name_of(ROUTE_TYPES, route["type"]))
    return [line]


def main():
    parser = PluginArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-H", "--hostname", required=True)
    parser.add_argument("-C", "--community", required=True)
    parser.add_argument("--timeout", type=int, default=5, help="timeout of one SNMP request")
    parser.add_argument("--deadline", type=int, default=30,
                        help="seconds for the whole check, below the service check timeout")
    args = parser.parse_args()

    if not ADDRESS_RE.match(args.hostname):
        raise PluginError("invalid host address")
    if not COMMUNITY_RE.match(args.community):
        raise PluginError("invalid SNMP community characters")
    if args.timeout < 1 or args.deadline < 1:
        raise PluginError("invalid timeout or deadline")

    deadline = time.monotonic() + args.deadline
    route = read_default_route(args.hostname, args.community, args.timeout, deadline)
    state = evaluate(route)

    print("{0} - {1} | {2}".format(
        STATE_NAMES[state], summarize(route, state), performance_data(route)))
    for line in details(route):
        print(line)
    return state


if __name__ == "__main__":
    try:
        sys.exit(main())
    except PluginError as error:
        print("UNKNOWN - {0}".format(error))
        sys.exit(UNKNOWN)
    except Exception as error:  # noqa: BLE001 - a plugin must never crash without a state
        print("UNKNOWN - unexpected error: {0}".format(type(error).__name__))
        sys.exit(UNKNOWN)
