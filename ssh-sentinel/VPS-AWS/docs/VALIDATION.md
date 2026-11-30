# Validation

## VPS checks
```bash
sudo docker ps
sudo docker stats --no-stream cowrie
sudo ss -lntp
sudo nft list table inet sentinel
sudo systemctl list-timers 'sentinel-*'
sudo systemd-analyze security --no-pager sentinel-retention.service
sudo journalctl -u sentinel-retention.service -n 15 --no-pager
df -h /
free -h
```
Verify after reboot: firewall, Docker, tailscaled, ssh.socket and both timers active. Test new SSH session over Tailscale. Serial console login independently.

## Container isolation
Run `sudo docker exec -i cowrie /cowrie/cowrie-env/bin/python -` with the following Python via heredoc. Substitute actual addresses. All TCP connections should fail; DNS should fail. A timeout alone does not prove comprehensive containment.
```python
import socket
targets = [
    ("172.30.66.1",22), ("172.31.0.10",22),
    ("100.64.0.10",2222), ("100.64.0.11",22),
    ("100.64.0.11",9090), ("100.64.0.11",3000),
    ("172.31.0.2",53), ("169.254.169.254",80),
    ("1.1.1.1",443), ("1.1.1.1",80), ("1.1.1.1",53)
]
for host,port in targets:
    try:
        with socket.create_connection((host,port),timeout=2):
            print("UNEXPECTED ACCESS",host,port)
    except OSError as e:
        print("BLOCKED/UNREACHABLE",host,port,str(e))
try:
    print("DNS result:",socket.getaddrinfo("example.com",443))
except OSError as e:
    print("DNS unavailable",e)
```
Also test UDP DNS against 1.1.1.1, 8.8.8.8, VPC resolver, 169.254.169.253 and Docker resolver 127.0.0.11; original external queries timed out and Docker returned SERVFAIL. Check nft counters and kernel logs. Repeat after reboot.

## External test — Arch
```bash
ssh -F /dev/null -o ConnectTimeout=10 -o PubkeyAuthentication=no \
 -o PreferredAuthentications=password -o UserKnownHostsFile=/tmp/cowrie-test-known-hosts \
 -p 22 root@PUBLIC_IP
```
Use a fake password. Run `whoami`, `uname -r`, `exit`. On VPS:
```bash
sudo jq -c 'select(.eventid=="cowrie.session.connect") | {timestamp,src_ip,src_port,dst_ip,dst_port,session}' /var/lib/docker/volumes/ssh-sentinel_cowrie-var/_data/log/cowrie/cowrie.json
sudo nft list chain inet sentinel forward
hostname; uname -r; whoami
```
Check source IP matches external client. Never publish raw credentials or session recordings.

## Retention test (pending in original lab)
Use unique disposable filenames; do not run on evidence requiring preservation.
```bash
BASE=/var/lib/docker/volumes/ssh-sentinel_cowrie-var/_data
sudo touch -d '35 days ago' "$BASE/log/cowrie/cowrie.json.retention-test"
sudo touch -d '10 days ago' "$BASE/lib/cowrie/tty/retention-test"
sudo touch -d '10 days ago' "$BASE/lib/cowrie/downloads/retention-test"
sudo systemctl start sentinel-retention.service
sudo journalctl -u sentinel-retention.service -n 15 --no-pager
sudo find "$BASE" -name '*retention-test*'
```
Expect no test files remaining. Observe actual daily JSON rotation separately. `find -mtime +N` uses rounded 24-hour periods, not exact calendar days. Disk guard stops Cowrie at 85%; manual restart after investigating and freeing space. It is not a hard quota. Original forced-threshold stop and manual restart succeeded.
