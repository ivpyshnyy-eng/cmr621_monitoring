# Alert runbooks

The operator runbooks for the individual alerts. One HTML page per alert and
host, opened from the alert, not from this index. The pages share
[`t2.css`](t2.css), a CRT style tactical display: dark background, amber and
red monospace, scanlines and state badges. A page has no external assets, so
it opens offline and prints readably.

## Index

| Runbook | Alert | Host |
| --- | --- | --- |
| [sw3.academy-memory-usage.html](sw3.academy-memory-usage.html) | Memory usage, warning at 80% | `sw3.academy` (10.7.99.6) |
| [rtr1.academy-power-supply.html](rtr1.academy-power-supply.html) | Power supply, CRITICAL when a supply is off or not functioning | `rtr1.academy` (10.7.0.101) |
| [rtr1.academy-default-route.html](rtr1.academy-default-route.html) | Default route, CRITICAL when the route is absent, invalid or its interface is down | `rtr1.academy` (10.7.0.101) |
| [wifi.academy-registered-caps.html](wifi.academy-registered-caps.html) | Registered CAPs, critical below 4 | `wifi.academy` (172.16.1.2) |
| [wifi.school-registered-caps.html](wifi.school-registered-caps.html) | Registered CAPs, critical below 3 | `wifi.school` (192.168.1.2) |
| [cap.floor1.academy-associated-wireless-clients.html](cap.floor1.academy-associated-wireless-clients.html) | Associated wireless clients, disabled in the inventory until the CAP firmware populates the MIB | `cap.floor1.academy` (172.16.0.1) |
| [cap.floor2.academy-associated-wireless-clients.html](cap.floor2.academy-associated-wireless-clients.html) | Associated wireless clients, disabled in the inventory until the CAP firmware populates the MIB | `cap.floor2.academy` (172.16.0.2) |
| [cap.floor3.academy-associated-wireless-clients.html](cap.floor3.academy-associated-wireless-clients.html) | Associated wireless clients, disabled in the inventory until the CAP firmware populates the MIB | `cap.floor3.academy` (172.16.0.3) |
| [cap.floor1-kz.academy-associated-wireless-clients.html](cap.floor1-kz.academy-associated-wireless-clients.html) | Associated wireless clients, disabled in the inventory until the CAP firmware populates the MIB | `cap.floor1-kz.academy` (172.16.0.4) |
| [cap.floor1.school-associated-wireless-clients.html](cap.floor1.school-associated-wireless-clients.html) | Associated wireless clients, disabled in the inventory until the CAP firmware populates the MIB | `cap.floor1.school` (192.168.0.1) |
| [cap.floor2.school-associated-wireless-clients.html](cap.floor2.school-associated-wireless-clients.html) | Associated wireless clients, disabled in the inventory until the CAP firmware populates the MIB | `cap.floor2.school` (192.168.0.2) |
| [cap.floor4.school-associated-wireless-clients.html](cap.floor4.school-associated-wireless-clients.html) | Associated wireless clients, disabled in the inventory until the CAP firmware populates the MIB | `cap.floor4.school` (192.168.0.4) |

## Conventions

- The file name is `<host>-<check-slug>.html`, with the check slug in lower
  case and hyphens, for example `sw3.academy-memory-usage.html`.
- The content is English, the page links `t2.css` and never inlines it.
- The page starts from the plugin output verbatim and ends with the
  verification and the escalation path.
- No address, OID, command or threshold is invented; every fact comes from the
  inventory, the Naemon objects or the vendor documentation.
- No secret is written into a runbook. The SNMP community is read
  interactively into a shell variable.

## Adding a runbook

Use the `cmr621-runbooks` skill, or copy `sw3.academy-memory-usage.html`, then
validate the page from the repository root:

```sh
python .opencode/skills/cmr621-runbooks/scripts/validate_runbook.py \
  docs/runbooks/<host>-<check-slug>.html
```

Add the new page to the index above in the same pull request.
