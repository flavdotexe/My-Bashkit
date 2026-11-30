#!/usr/bin/env bash
# Staged installer: does not change SSH, firewall or AWS ingress automatically.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID == 0 ]] || { echo "Run with sudo"; exit 1; }
case "${1:-}" in
 dependencies)
    apt-get update
    apt-get install -y curl wget git htop nano jq tcpdump dnsutils nmap nftables ca-certificates unattended-upgrades
    install -d -m 0755 /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    . /etc/os-release
    [[ $ID == ubuntu ]] || exit 1
    printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu %s stable\n' "$(dpkg --print-architecture)" "$VERSION_CODENAME" > /etc/apt/sources.list.d/docker.list
    apt-get update
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
    ;;
 stage)
    [[ $# == 3 ]] || { echo "Usage: $0 stage ADMIN_TAILSCALE_IPV4 VPS_TAILSCALE_IPV4"; exit 1; }
    python3 - "$2" "$3" <<'PY'
import ipaddress,sys
for v in sys.argv[1:]:
    assert ipaddress.IPv4Address(v) in ipaddress.IPv4Network("100.64.0.0/10")
PY
    dest=/root/sentinel-staged
    [[ ! -e $dest ]] || { echo "Staging directory already exists"; exit 1; }
    install -d -m 0700 "$dest"
    cp -a config systemd scripts compose.yaml .env.example "$dest/"
    sed -i "s/@ADMIN_IP@/$2/g" "$dest/config/sentinel.nft"
    sed -i "s/@TAILSCALE_IP@/$3/g" "$dest/config/99-sentinel.conf" "$dest/config/ssh-client.conf"
    nft -c -f "$dest/config/sentinel.nft"
    echo "Staged in $dest. Follow docs/DEPLOYMENT.md before applying."
    ;;
 maintenance)
    [[ -d /var/lib/docker/volumes/ssh-sentinel_cowrie-var/_data/log/cowrie ]] || { echo "Cowrie volume missing"; exit 1; }
    if ! getent passwd cowrie-retention >/dev/null; then
        if getent passwd 999 >/dev/null; then echo "UID 999 already assigned; review manually"; exit 1; fi
        getent group 999 >/dev/null || groupadd --system --gid 999 cowrie-retention
        useradd --system --uid 999 --gid 999 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin cowrie-retention
    fi
    [[ $(id -u cowrie-retention) == 999 && $(id -g cowrie-retention) == 999 ]] || exit 1
    install -o root -g 999 -m 0750 scripts/sentinel-retention /usr/local/sbin/
    install -o root -g root -m 0750 scripts/sentinel-disk-guard /usr/local/sbin/
    for f in systemd/sentinel-retention.service systemd/sentinel-retention.timer systemd/sentinel-disk-guard.service systemd/sentinel-disk-guard.timer; do
        install -m 0644 "$f" /etc/systemd/system/
    done
    install -d /etc/systemd/system/sentinel-retention.service.d
    install -m 0644 systemd/sentinel-retention.service.d/*.conf /etc/systemd/system/sentinel-retention.service.d/
    systemctl daemon-reload
    systemd-analyze verify sentinel-retention.service sentinel-disk-guard.service
    systemctl start sentinel-retention.service sentinel-disk-guard.service
    systemctl enable --now sentinel-retention.timer sentinel-disk-guard.timer
    ;;
 *) echo "Usage: $0 {dependencies|stage ADMIN_IP VPS_TAILSCALE_IP|maintenance}"; exit 1;;
esac
