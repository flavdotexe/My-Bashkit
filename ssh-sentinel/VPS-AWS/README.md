# SSH Sentinel — VPS AWS

Cloud-hosted SSH honeypot for defensive security research, network monitoring and threat telemetry.

## Why AWS?

My residential ISP uses Carrier-Grade NAT (CGNAT). The home network does not have a directly reachable public IPv4 address for unsolicited inbound SSH connections. Router port forwarding alone cannot overcome the provider's upstream NAT. A dynamic public IP would have been sufficient, but CGNAT prevented inbound reachability. Therefore I migrated the Cowrie sensor to an AWS EC2 instance while retaining my Arch Linux ThinkPad as the private administration and future monitoring workstation.

## Architecture

```mermaid
flowchart TD
    Internet -->|TCP 22| SG[AWS Security Group]
    SG --> FW[nftables and Docker DNAT]
    FW --> C[Cowrie isolated container]
    C --> L[Persistent JSON and TTY logs]
    L --> R[Retention Manager]
    D[Disk Guard] --> C
    A[Arch Linux ThinkPad] -->|Tailscale TCP 2222| S[Real OpenSSH]
    E[EC2 Serial Console] --> H[Ubuntu host recovery]
    L -. planned .-> X[Metrics exporter]
    X -. private scrape .-> P[Prometheus]
    P -. planned .-> G[Grafana]
```

## Implementation

- AWS EC2 t3.small, Ubuntu 24.04 LTS, encrypted 10 GiB gp3, standard CPU credits, IMDSv2 required with hop limit 1, no instance IAM role.
- Public IPv4 TCP/22 exclusively for Cowrie; administrative SSH bound to Tailscale TCP/2222, key-only authentication.
- Dedicated Docker bridge, static container IP, DNAT with source IP preservation, default-deny forwarding and blocked container-initiated egress.
- Cowrie 3.1.8 in original deployment; non-root UID/GID 999, dropped capabilities, no-new-privileges, 512 MiB RAM, one CPU, 128 PIDs, persistent volumes.
- Daily JSON rotation from Cowrie defaults, Docker stdout rotation, retention for rotated JSON (30 days), TTY and downloads (7 days), disk warning at 75% and stop at 85%.
- systemd sandbox with private bind mount, network isolation, syscall filtering and no capabilities. Serial console recovery validated.

## Observed results — November 27, 2026

| Check | Result |
|---|---|
| External SSH test | Passed; original source IPv4 preserved |
| Public Security Group | TCP/22 from 0.0.0.0/0 confirmed |
| Real SSH and emulated shell separation | Passed |
| Serial console | Login verified on /dev/ttyS0 |
| Reboot persistence | Passed |
| TCP egress and UDP DNS probes | Blocked/unreachable; Docker DNS SERVFAIL |
| Retention service execution | Passed |
| systemd exposure score | 5.8 MEDIUM to 0.6 SAFE |
| Disk guard forced threshold | Container stopped and manually restarted |
| Latest resource snapshot | Cowrie 55.68 MiB / 512 MiB; host disk 37% |
| Third-party activity | Not yet observed in the supplied logs |

The systemd score is a configuration heuristic, not proof of security. Actual deletion of aged files and daily rotation still need validation. The original GID 999 maps to systemd-journal; journal access is mitigated by sandbox path restrictions, but a dedicated group mapping is a future improvement. The disk guard is not a storage quota. Container isolation does not eliminate all escape risks.

## Files and deployment

See [deployment runbook](docs/DEPLOYMENT.md) and [validation runbook](docs/VALIDATION.md). `scripts/install.sh` provides staged installation; it deliberately does not automatically modify SSH, activate firewall rules or open AWS ingress. Review all changes from a verified serial console. Configuration files are reconstructed from the conversation, with public and private identifiers replaced by parameters where appropriate. This is not a byte-for-byte export from the VPS.

```text
VPS AWS/
  README.md
  compose.yaml
  .env.example
  .gitignore
  config/          nftables, OpenSSH, socket and client templates
  systemd/         firewall, Docker dependency, maintenance services and timers
  scripts/         installer, retention and disk guard
  docs/            deployment and validation
```

## Roadmap

Prometheus exporter with persistent counters and rotation-aware ingestion, private Tailscale scrape, Grafana threat dashboard, alerts and bounded-cardinality metrics. No exporter or dashboard is included in this infrastructure snapshot. Raw credentials, IP logs, private keys, AWS credentials and live instance identifiers must not be committed.

For authorized defensive research only. Do not enable outbound malware retrieval or use captured credentials. Monitor AWS costs and resource limits.
