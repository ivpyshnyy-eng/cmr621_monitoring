# The inventory

`bootstrap/inventory/devices.yml` is the source of truth for the monitored
devices. It mirrors the IPAM at `http://10.7.99.101:8000/api/ip-addresses/`,
see the synchronisation section of the README.

## Top level keys

| Key | Meaning |
| --- | --- |
| `schema_version` | the version of the structure, currently 1 |
| `admin_contact` | the contact assigned to every host and service, has to match the Thruk user name |
| `thresholds` | the warning and critical thresholds of the checks, see [checks.md](checks.md) |
| `devices` | the device list |

## The device fields

| Field | Meaning |
| --- | --- |
| `id` | the host name in Naemon, the `dns_name` of the IPAM record |
| `alias` | the description shown in the web interface |
| `kind` | `network` or `camera`, cameras receive ICMP only |
| `vendor` | `cisco`, `mikrotik` or `hikvision`, selects the vendor branch of the template |
| `address` | the address Naemon polls |
| `enabled` | whether the checks of the device run |
| `resource_checks` | render the CPU load and memory usage services of a MikroTik device, default `false`, set only after the HOST-RESOURCES-MIB objects are confirmed |
| `power_checks` | render the `Power supply` service of a Cisco device, default `false`, set only after the ENTITY-MIB and CISCO-ENTITY-FRU-CONTROL-MIB objects are confirmed |
| `default_route_checks` | render the `Default route` service of a Cisco device, default `false`, set only on a device whose default route is the path that has to be watched |
| `capsman_role` | `controller` or `cap` on a WiFi device, selects which wireless service the template renders, absent on every other device |
| `expected_caps` | the number of CAPs the inventory assigns to a controller, the registered CAPs service of the controller compares against it |
| `min_clients` | the minimum number of clients of a CAP, overrides `thresholds.wifi.min_clients`, `0` keeps the service informational |
| `clients_checks` | `true` renders the associated wireless clients service of a CAP, default `false` until the firmware populates the MIB objects |
| `snmp_profile` | the SNMP credential profile, currently one shared read-only community |
| `ipam_address` | the address the IPAM reports, kept for comparison |
| `ipam_tags` | the IPAM tags of the record, the audit trail of the host group classification |
| `hostgroups` | the Naemon host groups the device belongs to |
| `interfaces` | the interfaces in scope for the interface checks, resolved by name |

## The rendering rules

The startup playbook renders `bootstrap/templates/devices.cfg.j2` into the
site configuration. Three rules decide what appears in the core:

- **A device with an address becomes a host object.** The host groups of the
  device get their member this way, and the group becomes visible in the web
  interface.
- **A device that is not enabled keeps its host object with
  `active_checks_enabled 0`.** It is known to the core but is not checked.
  It shows up as `UP` with `never` as its last check, the note of the host
  says that its checks are not enabled yet.
- **A device without an address is not rendered at all.** Naemon requires an
  address for a host. The camera placeholders stay out of the configuration
  until their addresses are known.

The services of a device are rendered only when the device is enabled and
its kind is `network`. A MikroTik device receives the CPU load and memory
usage services only when `resource_checks` is `true`; the Cisco devices
receive them from the vendor branch without the flag. A Cisco device receives
the `Power supply` service only when `power_checks` is `true`.

`gw1.academy` is the only device with `resource_checks: true` today.
`rtr1.academy` is the only device with `power_checks: true` and the only one
with `default_route_checks: true`. The objects they
rely on are documented in [checks.md](checks.md).

## The validations of the playbook

The startup playbook rejects the configuration before it is written when

- an enabled device has no address, an unknown kind or no host group,
- a device references a host group that is not defined in
  `bootstrap/nagios/hostgroups.cfg`,
- a host name is used twice.

The cleanup step removes the `cmr621-*.cfg` files of previous deployments
from the site configuration directory before the current ones are installed,
so the directory holds exactly the files of the deployed revision.

## The monitored address of rtr1.academy

The IPAM reports `10.5.5.2` for `rtr1.academy` while the monitoring uses
`10.7.0.101`. The router answers on both addresses, so the inventory keeps
the monitored address in `address` and records the IPAM address in
`ipam_address`. The synchronisation script reports the difference as a note,
not as an error.
