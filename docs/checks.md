# Checks

The reference of the checks that are implemented. A check is active on the
monitoring VM only after its revision is merged to `main` and deployed by the
pipeline. The checks that are planned but not implemented yet are in
[planned-checks.md](planned-checks.md).

## The check set

Every enabled device receives the host alive check, an ICMP check through
the `generic-host` template. Every enabled network device additionally
receives the SNMP agent and uptime check, which proves that the SNMP agent
answers with the configured community and reports a recent re-initialization
of the device.

| Check | Command | Device class | Thresholds |
| --- | --- | --- | --- |
| Host alive | `check-host-alive` | every enabled device | 3 attempts |
| SNMP agent and uptime | `check_snmp_sysuptime_cmr621` | enabled network devices | critical below 600 s (60000 TimeTicks), 3 attempts |
| CPU load | `check_nwc_cpu_cmr621`, `check_mikrotik_cpu_cmr621` | enabled Cisco devices and `gw1.academy` | warning 80%, critical 95% |
| Memory usage | `check_nwc_memory_cmr621`, `check_mikrotik_memory_cmr621` | enabled Cisco devices and `gw1.academy` | warning 80%, critical 90% |
| Hardware health | `check_nwc_hardware_health_cmr621` | enabled Cisco switches | the thresholds of the vendor, read by the plugin |
| Power supply | `check_cisco_power_cmr621` | enabled Cisco devices with `power_checks: true`, today `rtr1.academy` | no numeric threshold: a single supply on is OK with a note, a missing second supply is WARNING, off or not functioning is CRITICAL, unknown is UNKNOWN |
| Default route | `check_cisco_default_route_cmr621` | enabled Cisco routers with `default_route_checks: true`, today `rtr1.academy` | no numeric threshold: a present default route on an up interface is OK, no route or a down interface is CRITICAL, an unreadable state is UNKNOWN |
| STP topology changes | `check_stp_changes_cmr621` | enabled Cisco switches | per VLAN: warning above 6 changes in 60 min, critical when new changes keep arriving in 3 checks in a row |
| CAPsMAN registered CAPs | `check_mikrotik_caps_cmr621` | WiFi controllers | critical below the expected CAP count |
| Associated wireless clients | `check_mikrotik_clients_cmr621` | WiFi CAPs with `clients_checks: true`, today none | informational until a minimum is set, warning below it; disabled after the 2026-12-12 survey, the firmware does not populate the table |
| Interface status | `check_nwc_interface_status_cmr621` | the interfaces of the inventory | expected up |
| Interface utilization | `check_nwc_interface_usage_cmr621` | the interfaces of the inventory | warning 80%, critical 90% of the link speed |
| Interface errors | `check_nwc_interface_errors_cmr621` | the interfaces of the inventory | the plugin defaults, calibrated later |
| Interface discards | `check_nwc_interface_discards_cmr621` | the interfaces of the inventory | the plugin defaults, calibrated later |

## SNMP agent and uptime

The command `check_snmp_sysuptime_cmr621` queries `sysUpTime.0`
(`1.3.6.1.2.1.1.3.0`) over SNMPv2c and compares the value with the critical
range `60000:`. The number is the critical threshold in TimeTicks, 1/100
second, so the configured 600 seconds become 60000 ticks. The template
computes it from `thresholds.uptime.critical_seconds`:

    check_command check_snmp_sysuptime_cmr621!60000

The state is OK at 60000 ticks or more and CRITICAL below 60000 ticks. No
warning state is used. `check_snmp` returns UNKNOWN when `snmpget` fails or
returns no numeric value before the plugin watchdog expires, for example
`External command error: Timeout: No Response from ...`.

In `check_snmp` 2.4.0 the plugin runs `snmpget` under an internal watchdog of
`timeout_interval * retries + 5` seconds, 30 seconds with the configured
`-t 5` and the default five retries. If the watchdog expires first, the plugin
kills `snmpget` and exits CRITICAL with `CRITICAL - Plugin timed out while
executing system call`, without performance data. This is a plugin timeout,
not a detected restart. If the plugin itself exceeds the service check timeout
of the core, Naemon reports its own timeout message and applies
`service_check_timeout_state`, CRITICAL by default; this result also carries
no uptime value.

The plugin output and the performance data carry the raw TimeTicks, for
example:

    SNMP OK - uptime 14096763 | uptime=14096763;;60000:
    SNMP CRITICAL - uptime 12345 | uptime=12345;;60000:

The service runs on every enabled network device; all 13 devices have an SNMP
profile today. The cameras are outside the SNMP scope: they are disabled and
have no address today, so they are not rendered and receive no checks. Once
they are enabled and addressed, they will receive the ICMP host check only.

**Status:** implemented and deployed. The `SNMP agent and uptime` service and
the 600-second threshold are present in the current production deployment.
The service state reports the SNMP response and uptime of each device; it is
not an overall health check of that device.

The check has these limits:

- `sysUpTime` is the time since the last re-initialization of the SNMP
  management subsystem, not a guaranteed device uptime. A restart of the SNMP
  agent alone produces the same result. The check detects a recent
  re-initialization, it does not establish the cause.
- The 32-bit TimeTicks counter wraps after about 497 days. The stateless
  threshold then sees a small value and reports a false CRITICAL until the
  counter passes 60000 ticks again, at most ten minutes. This is accepted, the
  check keeps no state.
- The service checks every five minutes and has three attempts one minute
  apart. While SNMP is reachable, the first check after a restart runs within
  five minutes and the third within seven, so the plugin returns CRITICAL
  while the uptime is still below ten minutes. This guarantee does not apply
  while SNMP is unavailable. A check interval of ten minutes or more can miss
  a restart even when SNMP is reachable.
- If SNMP is unavailable during the checks in the first ten minutes after a
  restart, those checks return UNKNOWN or a plugin timeout CRITICAL, and the
  restart can be missed. The next successful check may already see an uptime
  of 600 seconds or more, so an outage shorter than ten minutes can be enough,
  depending on when the scheduled checks fall.
- `check_snmp` requires a numeric value but does not validate the TimeTicks
  type or the 0 to 2^32-1 range. A numeric but out-of-range response would be
  evaluated as a number. SNMP encodes `sysUpTime` as an unsigned 32-bit
  TimeTicks, so this is not expected.

Every network device with an address is enabled. The CPU and memory checks
run on the Cisco devices and on the MikroTik router `gw1.academy`. The
`Power supply` check runs on `rtr1.academy`, which carries
`power_checks: true`; the Cisco switches keep the hardware health check. The
`Default route` check runs on the same router, which carries
`default_route_checks: true`. The
other MikroTik devices receive the host alive and the SNMP agent and uptime
checks until their resource objects are confirmed. The cameras stay disabled,
they have no address yet. The interfaces in scope
are resolved by name through the plugin, never by a hardcoded ifIndex:

| Device | Interface | Role |
| --- | --- | --- |
| `rtr1.academy` | `GigabitEthernet0/0/0` | uplink to the ISP |
| `rtr1.academy` | `GigabitEthernet0/0/1` | LAN, link to `sw3.academy` |
| `sw3.academy` | `GigabitEthernet0/43` | uplink to `rtr1.academy` |
| `sw3.school` | `Port-channel1` | EtherChannel to `sw3.academy`, the only path of the switch to the router |
| `sw3.school` | `GigabitEthernet0/45`, `GigabitEthernet0/46` | members of `Port-channel1`, the loss of one member is the loss of the redundancy |
| `sw3.academy` | `GigabitEthernet0/45`, `GigabitEthernet0/46` | members of `Port-channel1` to `sw3.school`, the loss of one member is the loss of the redundancy |

The STP check is the plugin `bootstrap/plugins/check_stp_changes_cmr621.py`,
which the playbook installs into `/omd/sites/demo/local/lib/nagios/plugins`.
It reads the operational VLANs from CISCO-VTP-MIB and, per VLAN, the
BRIDGE-MIB counter `dot1dStpTopChanges` through the Cisco community indexing
`<community>@<vlan>`, because PVST+ runs one spanning tree per VLAN. It keeps
the samples of the last 60 minutes in
`/omd/sites/demo/var/check_stp_cmr621/<address>.json` and counts the changes
per VLAN in that window. A burst that stopped keeps the warning until it
leaves the window, the check turns critical only while new changes keep
arriving. The first check only records a baseline, a counter that went down
after a restart resets it, and a VLAN that does not answer keeps its previous
samples. All SNMP requests share a deadline of 40 seconds. A VLAN without
active ports has no STP instance and is only counted in the output. The thresholds in
`bootstrap/inventory/devices.yml` are starting values, calibrate them from
the per VLAN performance data.

The CPU checks use five one-minute attempts, so that a brief spike does not
raise an alert. The errors and discards checks are rate based, they compare
counters over the check interval; their thresholds stay at the plugin
defaults until a baseline has been observed.

## CPU load and memory usage

The Cisco devices use `check_nwc_health` with its automatic vendor detection.
The MikroTik router `gw1.academy` uses the same plugin with
`--servertype=generic_hostresources`, because RouterOS does not expose the CPU
load and the memory usage through MIKROTIK-MIB (`1.3.6.1.4.1.14988`). It
publishes them through the standard HOST-RESOURCES-MIB:

- CPU: `hrProcessorLoad` (`1.3.6.1.2.1.25.3.3.1.2`), one row per processor.
- Memory: the `hrStorageTable` row whose `hrStorageType` is `hrStorageRam`;
  the usage is `hrStorageUsed / hrStorageSize` of that row.

The plugin selects the processor rows and the RAM row itself, the
configuration contains no index or OID. The CPU service has five one-minute
attempts, the memory service has three attempts five minutes apart. Both use
the thresholds of the inventory: CPU warning 80% and critical 95%, memory
warning 80% and critical 90%.

The checks are implemented in Git but not deployed yet. The HOST-RESOURCES-MIB
objects have not been confirmed on `gw1.academy` yet, because the device is
not reachable from the workstation that prepared the change. Confirm them
from the monitoring VM before the deployment:

```sh
snmpwalk -v2c -c <community> 10.5.5.1 1.3.6.1.2.1.25.3.3.1.2
snmpwalk -v2c -c <community> 10.5.5.1 1.3.6.1.2.1.25.2.3.1
```

The services are rendered only for a MikroTik device with
`resource_checks: true` in the inventory. Today only `gw1.academy` carries the
flag; the WiFi controllers and the access points keep the host and uptime
checks only.

## CAPsMAN and wireless clients

The plugin `bootstrap/plugins/check_mikrotik_wifi_cmr621.py`, which the
playbook installs into `/omd/sites/demo/local/lib/nagios/plugins`, reads the
wireless objects of MIKROTIK-MIB (`1.3.6.1.4.1.14988`):

- `CAPsMAN registered CAPs` on the controllers (`capsman_role: controller`):
  it walks `mtxrWlCMRemoteTable` (`.1.3.6.1.4.1.14988.1.1.1.11`) and reports
  the registered CAPs with their name and state; CRITICAL when fewer CAPs
  than `expected_caps` in the inventory are registered. The state column is
  reported verbatim. `thresholds.wifi.cap_running_states` lists the state
  values of a working CAP, compared case-insensitively; once it is filled a
  registered CAP in any other state no longer counts, so a CAP that stays in
  the table but does not work turns the check CRITICAL. The list is empty
  until the state values of working CAPs are read from the service output,
  no value is assumed. The performance data uses the Nagios range
  `expected:`, an alert below the expected count.
- `Associated wireless clients` on the CAPs (`capsman_role: cap`): it reads
  `mtxrWlRtabEntryCount` (`.1.3.6.1.4.1.14988.1.1.1.4`); WARNING when the
  count stays below the minimum. On CAPsMAN the clients may live in the
  table of the controller instead of the local registration table of the
  CAP, so the minimum is 0 by default (`thresholds.wifi.min_clients`) and
  the service stays informational until the live survey shows where the
  clients are counted; a positive `min_clients` on a device entry arms it,
  and the service renders only with `clients_checks: true`, see below.

The wireless tables of MIKROTIK-MIB are populated only by the firmwares that
implement them. A firmware that does not populate them ends the check with
UNKNOWN, `MIKROTIK-MIB ... not populated by this firmware`, instead of a
false OK. The live survey of 2026-12-12, run through the deployed services,
confirmed both outcomes: `mtxrWlCMRemoteTable` is populated on the
controllers and the `CAPsMAN registered CAPs` service is active
(`wifi.academy` reported 3 of 4 expected CAPs), while the current CAP
firmware does not populate `mtxrWlRtabEntryCount` and every clients check
ends in that UNKNOWN. To stop the hourly re-notification the template
renders the clients service only with `clients_checks: true`, which no CAP
carries today. Re-arm it after a firmware upgrade, or after a walk of the
controller confirms an alternative object:

```sh
snmpwalk -v2c -c <community> 172.16.1.2 1.3.6.1.4.1.14988.1.1.1.11
snmpwalk -v2c -c <community> 172.16.1.2 1.3.6.1.4.1.14988  # an alternative client object, if a firmware gains one
```

## Power supply

`rtr1.academy` runs the `Power supply` service with the plugin
`bootstrap/plugins/check_cisco_power_cmr621.py`, which the playbook installs
into `/omd/sites/demo/local/lib/nagios/plugins`. The service is rendered only
for a Cisco device with `power_checks: true` in the inventory; today only the
router carries the flag.

The planned check referred to `CISCO-ENVMON-MIB` and
`CISCO-POWER-REDUNDANCY-MIB`. Both are not implemented on the IOS-XE 17.9.5a
image of the router: a walk of `1.3.6.1.4.1.9.9.13` and
`1.3.6.1.4.1.9.9.14` returns `No Such Object`. The plugin uses the objects
that the device does expose:

| Object | OID | Use |
| --- | --- | --- |
| `entPhysicalClass` | `1.3.6.1.2.1.47.1.1.1.1.5` | select the entities of class `powerSupply(6)` |
| `entPhysicalName` | `1.3.6.1.2.1.47.1.1.1.1.7` | name of the supply in the output |
| `entPhysicalDescr` | `1.3.6.1.2.1.47.1.1.1.1.2` | model description of the supply |
| `cefcFRUOperState` | `1.3.6.1.4.1.9.9.117.1.1.2.1.2` | operational state of the FRU |

Only an entity of class `powerSupply(6)` that also has a
`cefcFRUOperState` row is counted as a physical supply. The plugin works by
the entity index, no index is hardcoded. On the router:

- entity `3` is `Power Supply Module 0`, a `250W AC Power Supply for Cisco
  ISR4430`, with `cefcFRUOperState.3 = 2 (on)`;
- entity `13` is `Power Supply 0`, also of class `powerSupply(6)`, but it has
  no `cefcFRUOperState` row. It is a logical object, not a second physical
  supply, and the plugin ignores it;
- entity `22` is `Power Supply Bay 1` of class `container(5)`. It is an empty
  bay, not a supply, and the plugin ignores it.

| `cefcFRUOperState` | Meaning | Result |
| --- | --- | --- |
| `1` | `unknown` | UNKNOWN |
| `2` | `on` | OK |
| `3` | `off` | CRITICAL |
| `4` | `notPresent` | WARNING when another supply is on, UNKNOWN when no supply is present |
| `5` | `notFunctioning` | CRITICAL |
| no row | not a physical supply | ignored |
| no counted supply | the device exposes none | UNKNOWN |

The router has one installed supply and one power cable. The check therefore
returns OK with the note that redundancy is not available:

    OK - 1 power supply on (Power Supply Module 0); single PSU, redundancy not available | psu_total=1 psu_on=1 psu_off=0
    Power Supply Module 0 (entity 3): on, 250W AC Power Supply for Cisco ISR4430

This is deliberate: a permanent UNKNOWN would alert on every check while the
router is healthy. The check reports a single supply as OK with a note, and it
reports CRITICAL when that supply is off or not functioning. If the device
exposes an additional `powerSupply(6)` entity with `notPresent` while another
one is on, the result is WARNING: the device runs without redundancy. The
empty bay of this router is a `container(5)`, so the check cannot see it and
the note stays the only redundancy statement.

The service runs every five minutes with three attempts one minute apart.
Every SNMP request shares a deadline of 30 seconds, below the service check
timeout of the core. The plugin never prints the community.

**Status:** implemented in Git, pending deployment. The objects above were
confirmed on `rtr1.academy` on 2026-12-12; the service becomes active with the
deployment of this revision.

The check has these limits:

- It reports the state of the supplies that the platform exposes. A supply
  that is not modeled as a FRU-controlled `powerSupply(6)` entity is invisible.
- The missing redundancy of a single-supply router cannot be detected by SNMP
  on this platform, because IOS-XE does not implement
  `CISCO-POWER-REDUNDANCY-MIB`.
- A power feed failure that keeps the supply `on` (for example a failed PDU
  outlet with a second feed still present) is outside this check.
- Voltage, current and power sensors of the supply are not evaluated. The
  temperature sensors of the router remain a separate, planned check.

## Default route

`rtr1.academy` runs the `Default route` service with the plugin
`bootstrap/plugins/check_cisco_default_route_cmr621.py`, which the playbook
installs into `/omd/sites/demo/local/lib/nagios/plugins`. The service is
rendered only for a Cisco device with `default_route_checks: true` in the
inventory; today only the router carries the flag.

The route is read from the standard `ipRouteTable` of IP-MIB, which every
Cisco IOS and IOS-XE image implements, so the check needs no vendor MIB:

| Object | OID | Use |
| --- | --- | --- |
| `ipRouteDest` | `1.3.6.1.2.1.4.21.1.1` | find the row with the destination `0.0.0.0` |
| `ipRouteIfIndex` | `1.3.6.1.2.1.4.21.1.2` | interface the route points to |
| `ipRouteNextHop` | `1.3.6.1.2.1.4.21.1.7` | next hop of the route |
| `ipRouteType` | `1.3.6.1.2.1.4.21.1.8` | `direct(3)`, `indirect(4)`, `invalid(2)` |
| `ipRouteProto` | `1.3.6.1.2.1.4.21.1.9` | how the route was learned |
| `ifDescr` | `1.3.6.1.2.1.2.2.1.2` | name of that interface |
| `ifOperStatus` | `1.3.6.1.2.1.2.2.1.8` | operational state of that interface |

One walk returns the whole route table, the plugin then issues a single
`snmpget` for the interface of the chosen row. The row is selected by the
destination value, never by a hardcoded index.

| Condition | State |
| --- | --- |
| the default route is present and its interface is `up(1)` | OK |
| `ipRouteType` is `invalid(2)`, the camouflage a routing protocol uses while it withdraws the route | CRITICAL |
| there is no row with the destination `0.0.0.0` | CRITICAL |
| the interface is `down(2)`, `testing(3)`, `dormant(5)`, `notPresent(6)` or `lowerLayerDown(7)` | CRITICAL |
| the route is indirect and reports no next hop | WARNING |
| the interface is `unknown(4)`, the row has no `ipRouteIfIndex`, or SNMP fails | UNKNOWN |

Example outputs of the unit tests, not captured from the device:

    OK - default route via 10.5.5.1 on GigabitEthernet0/0/0 (static, indirect) | default_routes=1 route_if_up=1
    0.0.0.0/0 via 10.5.5.1, GigabitEthernet0/0/0 (ifIndex 1), ifOperStatus up, proto static, type indirect
    CRITICAL - no default route in ipRouteTable | default_routes=0 route_if_up=0

The service runs every minute with three attempts one minute apart, so a route
that disappears for less than two minutes is not reported and a failover of
the routing protocol does not alert. Every SNMP request shares a deadline of
30 seconds, below the service check timeout of the core. The plugin never
prints the community.

**Status:** implemented in Git, pending deployment and live confirmation. The
`ipRouteTable` objects are standard MIB-II and every Cisco IOS image answers
them, but the default route of this router has not been read from the device
yet. Confirm it from the monitoring VM before the deployment:

```sh
snmpwalk -v2c -c <community> 10.7.0.101 1.3.6.1.2.1.4.21.1.1
snmpwalk -v2c -c <community> 10.7.0.101 1.3.6.1.2.1.4.21.1
```

The check has these limits:

- Only the first row with the destination `0.0.0.0` is reported. A second
  default route, for example a floating static one, is not evaluated, so a
  device that lost one of two default routes keeps an OK state.
- `ipRouteTable` is the global routing table. A default route inside a VRF is
  not visible without the community indexing of the VRF context, and this
  router has no VRF in scope.
- The next hop is not probed with ICMP: the monitoring VM does not have to
  reach it. The evidence is the operational state of the interface the route
  points to, so a next hop that fails behind a link that stays up is not
  detected. Where the next hop is a monitored device, its own `Host alive`
  check covers that.
- A default route that a routing protocol keeps in the table while the path
  behind it is broken is reported OK. The check states that a default route
  exists, not that the ISP path works.

## The commands

The check commands are defined in `bootstrap/nagios/commands.cfg`. The SNMP
commands read the community from the `$USER2$` macro, which the startup
playbook writes into the runtime resource file from the Docker secret. The
`check_nwc_health` based commands resolve the interfaces by name and keep
their rate state in `/omd/sites/demo/var/check_nwc_health`.

`check_snmp_sysuptime_cmr621` takes the critical threshold as `$ARG1$` in
TimeTicks and appends the colon of the Nagios range, so the rendered value is
`-c 60000:`. The template computes `$ARG1$` from
`thresholds.uptime.critical_seconds`.

`check_cisco_power_cmr621` calls the local plugin with the host address and
the `$USER2$` community. It has no threshold arguments: the state is derived
from the operational state reported by the device.

`check_cisco_default_route_cmr621` calls the local plugin with the host
address and the `$USER2$` community. It has no threshold arguments either: the
state is derived from the route and from the operational state of the
interface the route points to.

## Notifications

Every host and every service carries the contact `omdadmin`, the same name
as the Thruk user, defined in `bootstrap/nagios/contacts.cfg`. Its
notifications go to Telegram through `bootstrap/nagios/notifications.cfg`:
WARNING, CRITICAL, UNKNOWN and the OK recovery for services, DOWN,
UNREACHABLE and UP for hosts. `bootstrap/scripts/notify_telegram_cmr621.sh`
reads the bot token and the chat id from `secrets/.env` (mounted read-only
into the container; the alert is skipped when the file is absent) and posts
the message; the token never appears in the process arguments or the logs. While
a state stays non-OK the notification repeats once an hour
(`notification_interval 60`), see [troubleshooting.md](troubleshooting.md).

Each alert has an operator runbook in [runbooks/](runbooks/) when one exists;
the [index](runbooks/README.md) lists the alerts that are covered.

## What is intentionally absent

- The `Associated wireless clients` check is absent on the CAPs: the current
  firmware does not populate `mtxrWlRtabEntryCount`, the 2026-12-12 live
  survey ended in UNKNOWN, and the inventory keeps `clients_checks` false
  until a firmware upgrade or a confirmed alternative object.
- The MikroTik WiFi controllers and access points receive no CPU and memory
  checks, because their HOST-RESOURCES-MIB objects are not confirmed yet and
  the inventory does not set `resource_checks` for them.
- PoE checks are absent, the switches expose no POWER-ETHERNET-MIB objects.
- Port security checks are absent, port security is not confirmed on the
  switches.
- Temperature and hardware sensor checks are absent on `rtr1.academy`; the
  power supply state is implemented as the `Power supply` service. The
  MikroTik devices receive no hardware checks yet, they are planned in
  [planned-checks.md](planned-checks.md). The Cisco switches receive the
  hardware health check.
- Cameras are outside the SNMP scope; once they are enabled and addressed,
  they receive the ICMP host check only, with no SNMP, RTSP or ONVIF checks.
- The pipeline build notifications to Telegram are a separate concern from
  the monitoring alerts, see [ci-cd.md](ci-cd.md).
