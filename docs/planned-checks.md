# Planned checks per device class

Additional checks, on top of the checks that are already implemented: host
alive, SNMP agent and uptime, the power supply state and the default route of
rtr1.academy, for the
enabled Cisco devices the CPU load and memory usage, for the MikroTik router
gw1.academy CPU load and memory usage, and, for the interfaces in scope,
status, utilization, errors and discards.

Status of the document: planning. Most of the checks below are not implemented
yet. The implemented checks carry a Status line and are documented in
[checks.md](checks.md).

## Preconditions on the devices

The checks rely on objects the devices have to expose over SNMPv2c with the
read-only community. They have to be confirmed per device before the
thresholds are fixed.

For the Cisco devices, rtr1.academy, sw3.school and sw3.academy:

```sh
snmpwalk -v2c -c <community> <address> 1.3.6.1.2.1.1        # SNMPv2-MIB
snmpwalk -v2c -c <community> <address> 1.3.6.1.2.1.2.2.1    # IF-MIB
snmpwalk -v2c -c <community> <address> 1.3.6.1.2.1.4        # ipRouteTable
snmpwalk -v2c -c <community> <address> 1.3.6.1.4.1.9.9.13    # CISCO-ENVMON-MIB
snmpwalk -v2c -c <community> <address> 1.3.6.1.4.1.9.9.14    # CISCO-POWER-REDUNDANCY-MIB
snmpwalk -v2c -c <community> <address> 1.3.6.1.4.1.9.9.109   # CISCO-PROCESS-MIB
snmpwalk -v2c -c <community> <address> 1.3.6.1.2.1.47.1.1.1.1.5  # ENTITY-MIB entPhysicalClass
snmpwalk -v2c -c <community> <address> 1.3.6.1.4.1.9.9.117       # CISCO-ENTITY-FRU-CONTROL-MIB
```

On `rtr1.academy` the `CISCO-ENVMON-MIB` and
`CISCO-POWER-REDUNDANCY-MIB` walks return `No Such Object` on IOS-XE 17.9.5a.
The power supply check uses the last two walks, see the section below.

For the MikroTik devices, gw1.academy, wifi.academy, wifi.school and the
seven CAPs. RouterOS 7 exposes its own MIB, some objects depend on the
firmware and on the configuration of the device:

```sh
snmpwalk -v2c -c <community> <address> 1.3.6.1.2.1.2.2.1    # IF-MIB
snmpwalk -v2c -c <community> <address> 1.3.6.1.4.1.14988     # MIKROTIK-MIB
```

CPU load and memory usage are not part of MIKROTIK-MIB. RouterOS publishes
them through the standard HOST-RESOURCES-MIB:

```sh
snmpwalk -v2c -c <community> <address> 1.3.6.1.2.1.25.3.3.1.2  # hrProcessorLoad
snmpwalk -v2c -c <community> <address> 1.3.6.1.2.1.25.2.3.1     # hrStorageTable, the RAM row
```

# Checks for rtr1.academy, the Cisco ISR4431 edge router

## 1. Default route and next hop reachability

- **Detects:** the uplink is physically up, but there is no route to the
  internet, or the next hop does not answer. The router stays reachable from
  the management network, so the host check stays green.
- **Implementation:** `ipRouteTable` (`1.3.6.1.2.1.4.21`) or
  `ipCidrRouteTable` (CISCO-IP-ROUTE-MIB) for the default route, plus a
  reachability check of the next hop.
- **State:** CRITICAL when no default route is present in the table, or when
  the next hop does not answer.
- **Open:** is the default route static or learned? A learned route changes
  the table during a convergence, the check needs a grace period to avoid
  false positives.
- **Status:** implemented in Git as the `Default route` service of
  `rtr1.academy`, pending deployment. The plugin reads the standard
  `ipRouteTable` of IP-MIB and the operational state of the interface the
  route points to; the next hop is not probed with ICMP. The route type and
  the protocol are reported, so a static and a learned default route are
  distinguishable in the output. The grace period comes from the check
  attempts: three attempts one minute apart. The live objects are not
  confirmed yet, the walk below is the first step of the deployment
  verification, see [checks.md](checks.md):

  ```sh
  snmpwalk -v2c -c <community> 10.7.0.101 1.3.6.1.2.1.4.21.1
  ```

## 2. Unexpected restart of the device

- **Detects:** a device that re-initialized within the last ten minutes and
  runs normally again now. The check cannot establish whether the cause was a
  reboot, a crash, a watchdog reset, a power event or a restart of the SNMP
  agent.
- **Implementation:** `sysUpTime` (`1.3.6.1.2.1.1.3.0`) through the existing
  `check_snmp_sysuptime_cmr621` command of the `SNMP agent and uptime`
  service. The critical threshold is `thresholds.uptime.critical_seconds` in
  the inventory, 600 seconds, which the template converts to 60000 TimeTicks.
  `check_snmp` reports the value in TimeTicks, in the plugin output and in the
  performance data.
- **State:** OK when `sysUpTime` is at least 600 seconds (60000 TimeTicks),
  CRITICAL below that, UNKNOWN when the SNMP query fails or returns no numeric
  value before the plugin's internal watchdog fires. A plugin watchdog timeout
  is also CRITICAL and carries no uptime value, see [checks.md](checks.md).
  While SNMP is reachable, a restart inside the last ten minutes is reported.
- **Note:** applies to every enabled network device; all 13 devices have an
  SNMP profile today. The cameras are outside the SNMP scope by policy; they
  are disabled and have no address today, so they receive no checks, and once
  enabled and addressed they will receive the ICMP host check only.
- **Status:** implemented and deployed. The `SNMP agent and uptime` service and
  the 600-second threshold are present in the current production deployment.
  The service state reports the SNMP response and uptime of each device; it is
  not an overall health check of that device. The counter wrap, the SNMP agent
  restart and the detection window are documented in [checks.md](checks.md).

## 3. Power supply and loss of redundancy

- **Detects:** one power supply of the router failed. The device keeps
  running, but without any redundancy, so the next failure takes the edge
  router down. A router with a single supply has no redundancy to lose, the
  check reports that state with a note.
- **Implementation:** ENTITY-MIB, `entPhysicalClass`
  (`1.3.6.1.2.1.47.1.1.1.1.5`), `entPhysicalName` and `entPhysicalDescr`,
  plus CISCO-ENTITY-FRU-CONTROL-MIB, `cefcFRUOperState`
  (`1.3.6.1.4.1.9.9.117.1.1.2.1.2`). The originally planned
  CISCO-POWER-REDUNDANCY-MIB and CISCO-ENVMON-MIB are not implemented on
  this IOS-XE release, both walks return `No Such Object`. Only an entity of
  class `powerSupply(6)` with a `cefcFRUOperState` row is a physical supply;
  the logical `Power Supply 0` entity without a FRU row is ignored. The
  plugin is `bootstrap/plugins/check_cisco_power_cmr621.py`, it resolves the
  entities by their class, no index is hardcoded.
- **State:** OK when every counted supply is on; a single supply adds the
  note that redundancy is not available. WARNING when an additional
  `powerSupply(6)` entity is `notPresent` while another supply is on, the
  device runs without redundancy. CRITICAL when a supply is `off` or
  `notFunctioning`. UNKNOWN when the state is `unknown`, no supply is
  present or no FRU-controlled supply is found.
- **Note:** the router has one installed 250W AC supply, one power cable and
  an empty `Power Supply Bay 1` of class `container(5)`. The platform does
  not expose the redundancy state, so the check cannot distinguish a
  single-supply chassis from a two-supply chassis with an empty bay. The
  single-supply OK result is deliberate, a permanent UNKNOWN would alert
  while the router is healthy.
- **Status:** implemented in Git as the `Power supply` service of
  `rtr1.academy`, pending deployment. The objects were confirmed on the
  device on 2026-12-12, see [checks.md](checks.md).

## 4. Inlet temperature

- **Detects:** the router overheats in the cabinet. A fan failure or a blocked
  airflow shows up here long before the device stops.
- **Implementation:** CISCO-ENVMON-MIB, the temperature table with the inlet
  sensor. The leaf object and the index of the inlet sensor have to be read
  from the device.
- **State:** OK, WARNING and CRITICAL with the thresholds of the vendor.
  The thresholds must not be invented, the operating range of the platform is
  the reference.
- **Note:** the device exposes several sensors, the inlet one is the relevant
  one for the ambient temperature of the cabinet.

# Checks for the Cisco switches, sw3.school and sw3.academy

The switches already receive CPU load and memory usage checks, because their
vendor is `cisco`. They receive no interface checks, because the inventory
defines no interfaces for them yet. The prerequisite is therefore to add the
uplink interfaces to the inventory, the existing interface checks render
themselves.

## 1. PoE budget and per port consumption

- **Detects:** the power budget of the switch is exhausted or a port draws an
  unexpected amount of power. A switch that runs out of PoE drops connected
  devices one by one, with every device on it green.
- **Implementation:** CISCO-POE-MIB, the power Ethernet groups. The objects
  and the per port detail depend on the model and have to be read from the
  device.
- **State:** CRITICAL when the budget is exhausted, WARNING at a configured
  share of the budget.
- **Open:** are the two Catalyst 2960 PoE models at all? The platform comes
  with and without PoE, a switch without PoE has no such objects.
- **Status:** not applicable. Both switches answer the POWER-ETHERNET-MIB
  objects with `No Such Instance`, they have no PoE.

## 2. Spanning tree topology change rate

- **Detects:** an unstable switching fabric, a loop or a flapping port. The
  switch stays reachable, the topology changes do not.
- **Implementation:** BRIDGE-MIB, `dot1dStpTopChanges` as a delta over the
  check interval, per VLAN.
- **State:** WARNING above a configured rate over an interval, CRITICAL on a
  sustained rate.
- **Open:** the rate has to be calibrated with a baseline first, the same
  way the interface error checks are calibrated.
- **Status:** deployed as the `STP topology changes` service, per VLAN
  through `community@vlan`, with starting thresholds, see
  [checks.md](checks.md).

## 3. Hardware health, temperature, fans and power supplies

- **Detects:** an overheating switch, a failed fan or a failing power supply
  in the cabinet.
- **Implementation:** CISCO-ENVMON-MIB, `ciscoEnvMon*` objects. `check_nwc_health`
  has a hardware health mode for Cisco devices, the mode and the supported
  objects have to be confirmed per platform.
- **State:** OK, WARNING and CRITICAL with the thresholds of the vendor.
- **Status:** deployed for both switches as the `Hardware health` service,
  see [checks.md](checks.md).

## 4. Port security violations

- **Detects:** a rogue or an unexpected device on an access port. In a school
  environment this is the most common way a student side incident starts.
- **Implementation:** CISCO-PORT-SECURITY-MIB, the violation counters. The
  MIB and the objects depend on the IOS release and have to be read from the
  device.
- **State:** WARNING on a violation, the check has to distinguish between a
  violation on an expected port and one on a port that is configured for
  auto recovery.
- **Open:** port security has to be configured on the switch, without it
  there are no objects to read.
- **Status:** not implemented, port security is not confirmed on the
  switches.

## 5. Availability of the uplink to the router

- **Detects:** the switch is reachable, but its uplink to the router is down
  or flapping.
- **Implementation:** the existing interface checks, once the uplink
  interfaces are defined in the inventory. No new check needed, only an
  inventory entry.
- **State:** CRITICAL on a down uplink, the error and discard checks report
  the quality of the link.
- **Status:** deployed. `sw3.academy` uses `GigabitEthernet0/43`, the
  direct link to `rtr1.academy`. `sw3.school` has no direct link to the
  router, it uses `Port-channel1`, the EtherChannel to `sw3.academy`. The
  members `GigabitEthernet0/45` and `GigabitEthernet0/46` are monitored on
  both switches, so the loss of one member is reported although the port
  channel stays up.

# Checks for the MikroTik router, gw1.academy

The router receives the CPU load and memory usage services through the
standard HOST-RESOURCES-MIB, because RouterOS does not publish these metrics
in MIKROTIK-MIB. The services are rendered only for a MikroTik device with
`resource_checks: true` in the inventory; today only gw1.academy carries the
flag. The objects still have to be confirmed on the device before the first
deployment.

## 1. CPU load

- **Detects:** an overloaded router. The routing, the firewall and the
  connection tracking of the whole site share one CPU.
- **Implementation:** HOST-RESOURCES-MIB, `hrProcessorLoad`
  (`1.3.6.1.2.1.25.3.3.1.2`), one row per processor, through
  `check_nwc_health --servertype=generic_hostresources --mode=cpu-load`.
  MIKROTIK-MIB (`1.3.6.1.4.1.14988`) has no CPU load object.
- **State:** the same thresholds as the Cisco devices, warning 80, critical
  95, sustained by five one-minute attempts.
- **Status:** implemented in Git as the `CPU load` service of `gw1.academy`,
  pending deployment and live confirmation of the objects.

## 2. Memory usage

- **Detects:** memory pressure on the router, a classic cause for a crash of
  RouterOS under load.
- **Implementation:** HOST-RESOURCES-MIB, the `hrStorageTable` row whose
  `hrStorageType` is `hrStorageRam`; the usage is `hrStorageUsed` over
  `hrStorageSize` of that row, through
  `check_nwc_health --servertype=generic_hostresources --mode=memory-usage`.
  MIKROTIK-MIB has no memory object.
- **State:** the same thresholds as the Cisco devices, warning 80, critical
  90, three attempts five minutes apart.
- **Status:** implemented in Git as the `Memory usage` service of
  `gw1.academy`, pending deployment and live confirmation of the objects.

## 3. Board health, temperature and voltage

- **Detects:** an overheating board or an out of range input voltage.
- **Implementation:** MIKROTIK-MIB, the health objects. The temperature and
  the voltage depend on the board model, the objects have to be read from the
  device.
- **State:** the thresholds of the vendor for the board model.

## 4. DHCP pool usage

- **Detects:** the DHCP pool of the site is exhausted and new devices cannot
  get an address, while everything else looks healthy.
- **Implementation:** MIKROTIK-MIB, the DHCP lease objects. RouterOS 7 does
  not expose every DHCP detail over SNMP, the coverage has to be confirmed
  on the device. Without a MIB object the fallback is a count of the leases
  through the RouterOS API, which needs a different kind of plugin.
- **State:** WARNING above a configured share of the pool size.

## 5. Availability of the uplink to rtr1.academy

- **Detects:** the router is reachable, but its link to the Cisco router is
  down or flapping.
- **Implementation:** the existing interface checks, once the interface is
  defined in the inventory. No new check needed, only an inventory entry.

# Checks for the WiFi devices

The class covers the two controllers, wifi.academy and wifi.school, and the
seven access points, the `cap.*` hosts. All of them are MikroTik devices, the
MIKROTIK-MIB applies to all of them and its objects have to be confirmed per
model. The CAPs run RouterOS as CAPsMAN clients, the SNMP coverage of the
wireless state is partial and has to be verified first.

## 1. Associated clients of an access point

- **Detects:** an access point that serves nobody while the site expects
  clients on it, and the capacity trend of the wireless network.
- **Implementation:** MIKROTIK-MIB, the wireless client objects. The exact
  objects depend on the firmware and have to be read from the device, the
  SNMP coverage of the wireless state in RouterOS 7 is partial.
- **State:** WARNING when the client count is zero on an access point that
  should serve clients, or when it exceeds the planned capacity of the AP.
- **Note:** the zero client check has to know which access points are
  expected to serve clients, the inventory is the place for that.
- **Status:** implemented and deployed, then disabled in the inventory. The
  live survey of 2026-12-12 through the deployed service showed that the
  current CAP firmware does not populate `mtxrWlRtabEntryCount`; the check
  ends in UNKNOWN `not populated by this firmware` and would repeat the
  alert every hour. The template renders the service only with
  `clients_checks: true`, which no CAP carries today; re-arm it after a
  firmware upgrade or a confirmed alternative object, with `min_clients`
  set from the survey.

## 2. Radio operational state

- **Detects:** a disabled or a stuck radio. The host is up and pingable, the
  radio serves nothing.
- **Implementation:** MIKROTIK-MIB, the wireless interface objects, the radio
  state, the frequency and the channel. The objects have to be read from the
  device.
- **State:** CRITICAL when the radio of a configured SSID is not enabled, or
  when the frequency and the channel deviate from the inventory.

## 3. Registration of an access point at the controller

- **Detects:** a CAP that lost its controller and serves nothing. The host
  itself is up, the wireless service is gone.
- **Implementation:** the state of the CAPsMAN registration on the CAP. The
  SNMP coverage of CAPsMAN is partial, the objects have to be verified. The
  fallback is a reachability check of the controller from the CAP.
- **State:** CRITICAL when the CAP is not registered at its controller.

## 4. Registered access points on the controllers

- **Detects:** a capacity loss of the wireless network. The controller is
  green, but it lost some of its access points.
- **Implementation:** MIKROTIK-MIB or the CAPsMAN state on wifi.academy and
  wifi.school, the number of registered CAPs. The SNMP coverage has to be
  verified, otherwise the count goes through the RouterOS API.
- **State:** CRITICAL when the count drops below the number of CAPs that the
  inventory assigns to the controller.
- **Status:** implemented, deployed and live-confirmed on 2026-12-12:
  `mtxrWlCMRemoteTable` is populated and `wifi.academy` reported
  `CRITICAL - 3 CAPs registered, expected 4`. In the same window
  `cap.floor2.academy` stopped answering SNMP, the likely cause of the
  missing CAP, to be confirmed on the device and at the controller.
  `wifi.school` runs the same revision; its live output was not captured.

## 5. Board health and unexpected restart

- **Detects:** an overheating access point and a device that re-initialized.
  A restarted CAP is a coverage hole that nobody notices while it is up again.
- **Implementation:** MIKROTIK-MIB for the board health objects, which are not
  implemented yet. The restart part uses the existing `SNMP agent and uptime`
  service, which queries `sysUpTime` (`1.3.6.1.2.1.1.3.0`) on every enabled
  WiFi device; the critical threshold becomes active only with the deployment
  of this revision.
- **State:** the thresholds of the vendor for the board model; the restart
  state is the one of the uptime check, see [checks.md](checks.md).
- **Status:** unexpected restart implemented; board health not implemented.
  The restart threshold becomes active when a deployment includes this
  revision.

# Order of implementation

| Check | Device class | Effort | Value | Depends on |
| --- | --- | --- | --- | --- |
| Unexpected restart (implemented) | every enabled network device | low | high | nothing |
| CPU load (implemented) | MikroTik router | low | high | HOST-RESOURCES-MIB confirmed |
| Memory usage (implemented) | MikroTik router | low | high | HOST-RESOURCES-MIB confirmed |
| Up-link interfaces in the inventory | switches and router | low | high | deployed for the switches |
| Board health | MikroTik devices | low | medium | the MIKROTIK-MIB objects |
| Default route and next hop (implemented) | edge router | medium | high | IP-MIB confirmed, live route pending |
| PoE budget | switches | medium | medium | not applicable, no PoE |
| Associated clients (disabled in the inventory) | WiFi devices | high | high | a firmware that populates the table, or an alternative object |
| Radio state | WiFi devices | high | high | the wireless objects confirmed |
| CAP registration | WiFi devices | high | high | CAPsMAN coverage confirmed |
| Registered CAPs (deployed, live-confirmed) | controllers | high | high | confirmed on wifi.academy, wifi.school output pending |
| Hardware health | Cisco devices | low | medium | deployed for the switches |
| STP topology changes | switches | low | medium | deployed, thresholds to calibrate |
| Port security | switches | medium | medium | port security not confirmed |
| DHCP pool usage | MikroTik router | high | medium | the DHCP objects or the API |
| Power supply (implemented) | edge router | medium | medium | ENTITY-MIB and FRU control confirmed |

The wireless checks are the most valuable and the most uncertain at the same
time. The SNMP coverage of the wireless state of RouterOS 7 decides whether
they are possible at all. The live survey of 2026-12-12, run through the
deployed services, settled half of it: the controller table
`mtxrWlCMRemoteTable` is populated and the registered CAPs check is active,
while the current CAP firmware does not populate `mtxrWlRtabEntryCount`, so
the clients service is disabled in the inventory (`clients_checks` stays
false) until a firmware upgrade or a confirmed alternative object.

# How the checks would be wired in

- `bootstrap/nagios/commands.cfg`: the check commands. The plain SNMP checks,
  the restart check, the route check and the interface checks are
  `check_snmp` queries. The hardware health of the Cisco devices goes through
  `check_nwc_health`. The power supply of `rtr1.academy` uses the local plugin
  `check_cisco_power_cmr621`, which the playbook installs next to the STP
  plugin. The CPU and memory checks of `gw1.academy` use `check_nwc_health`
  with `--servertype=generic_hostresources` and the HOST-RESOURCES-MIB. The
  remaining MikroTik checks need either a MIKROTIK-MIB aware plugin or plain
  `check_snmp` queries against the confirmed objects.
- `bootstrap/templates/devices.cfg.j2`: the services, in a branch per vendor
  and device class. The template renders the Cisco specific checks for
  `vendor == 'cisco'`, the power supply service when the device carries
  `power_checks: true`, and the CPU and memory services for
  `vendor == 'mikrotik'` when the device carries `resource_checks: true`.
- `bootstrap/inventory/devices.yml`: the thresholds next to the existing CPU
  and memory thresholds, and the inventory entries that carry the expected
  wireless state, which access points serve clients and which controller they
  belong to. The inventory stays the source of truth.
- The cameras are outside the SNMP scope: they are disabled and have no
  address today, so they receive no checks. Once they are enabled and
  addressed, they will receive the ICMP host check only, with no SNMP, RTSP or
  ONVIF checks unless the owner asks for them.

# Open items for the routing session check

The state of the BGP or OSPF session with the ISP is the most valuable check
for the edge router and it is not part of this document, because it needs a
check of its own. `bgpPeerState` (`1.3.6.1.2.1.15.3.1.2`) and `ospfNbrState`
(`1.3.6.1.2.1.14.10.1.6`) carry the state, everything else depends on which
protocol the session uses. That has to be established first.

The same applies to the routing session between rtr1.academy and gw1.academy,
if the site uses a routing protocol there.
