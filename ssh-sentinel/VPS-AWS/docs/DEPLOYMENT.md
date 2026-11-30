# Deployment runbook

Reconstructed from the lab, not a live export. Use a dedicated Ubuntu 24.04 EC2 instance. Keep an existing administrative session open. Do not run on a shared Docker host: the forwarding policy drops unrelated forwarded traffic.

## 1. AWS — Kali CLI
Use an IAM identity with scoped permissions, not root access keys. Set `REGION=us-east-1`, `ADMIN_PUBLIC_IP`, `VPC`, `SUBNET`, `AMI` (verify Canonical owner 099720109477), `SG` and `INSTANCE` to your own values. The original used default VPC, us-east-1a, t3.small, standard CPU credits, encrypted 10 GiB gp3, public IPv4, no instance role. Costs and credits must be checked independently.

On Arch: `ssh-keygen -t ed25519 -a 100 -f ~/.ssh/aws-sentinel -C aws-ssh-sentinel`. Copy only the public key into Kali and import:
```bash
aws ec2 import-key-pair --region "$REGION" --key-name ssh-sentinel --public-key-material fileb:///tmp/aws-sentinel.pub
aws ec2 create-security-group --region "$REGION" --group-name ssh-sentinel-sg --description "SSH Sentinel" --vpc-id "$VPC"
aws ec2 authorize-security-group-ingress --region "$REGION" --group-id "$SG" --protocol tcp --port 22 --cidr "$ADMIN_PUBLIC_IP/32"
aws ec2 run-instances --region "$REGION" --image-id "$AMI" --instance-type t3.small \
 --key-name ssh-sentinel --security-group-ids "$SG" --subnet-id "$SUBNET" \
 --associate-public-ip-address --count 1 --credit-specification CpuCredits=standard \
 --metadata-options HttpTokens=required,HttpEndpoint=enabled,HttpPutResponseHopLimit=1 \
 --block-device-mappings '[{"DeviceName":"/dev/sda1","Ebs":{"VolumeSize":10,"VolumeType":"gp3","DeleteOnTermination":true,"Encrypted":true}}]' \
 --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=ssh-sentinel}]'
aws ec2 enable-serial-console-access --region "$REGION"
```
Serial console enablement is account/region scoped. Restrict IAM access. On VPS set a strong unique local password with `sudo passwd ubuntu`; verify serial login through AWS console (`tty` -> `/dev/ttyS0`). Never enable SSH password authentication.

## 2. VPS — bootstrap
Connect using the imported key. Set hostname `sudo hostnamectl set-hostname ssh-sentinel`.
Run `sudo bash scripts/install.sh dependencies`. Install Tailscale using the official instructions (https://tailscale.com/download/linux), then `sudo tailscale up --accept-dns=false`. Confirm overlay connectivity from Arch. Verify interface names (`ip -br a`); templates assume ens5 and tailscale0. Stage using `sudo bash scripts/install.sh stage ADMIN_TAILSCALE_IP VPS_TAILSCALE_IP` (replace arguments). Back up `/etc/ssh`, `nft list ruleset`, and `iptables-save` before changes.

## 3. VPS — SSH migration
With serial recovery verified, install staged `00-sentinel-hardening.conf` into `/etc/ssh/sshd_config.d/` and `99-sentinel.conf` into `/etc/systemd/system/ssh.socket.d/` (create directories). Run `sudo sshd -t`, `sudo systemctl daemon-reload`, `sudo systemctl restart ssh.socket`. If an existing ssh.service still owns the old listener, inspect socket/service state from serial console and restart as needed. Check `ss -lntp` and effective `sshd -T`. From Arch test `ssh -i ~/.ssh/aws-sentinel -p 2222 ubuntu@VPS_TAILSCALE_IP`. Only then revoke bootstrap public TCP/22 rule using the same CIDR. Confirm no ingress. Install rendered client alias in ~/.ssh/config manually.

## 4. VPS — firewall
Install staged `sentinel.nft` to `/etc/nftables.d/sentinel.nft` and `sentinel-firewall.service` to `/etc/systemd/system/`. Run `sudo nft -c -f /etc/nftables.d/sentinel.nft`, `sudo systemctl daemon-reload`, `sudo systemctl enable --now sentinel-firewall.service`. Verify new SSH connection, DNS and apt. Do not enable a competing nftables service that flushes all tables. Do not flush Docker/Tailscale rules. Install `systemd/docker.service.d/99-sentinel-firewall.conf` into `/etc/systemd/system/docker.service.d/`, daemon-reload. Firewall is designed for Docker's iptables backend with nft compatibility, not native Docker nftables backend.

## 5. VPS — Cowrie
```bash
sudo docker network create --driver bridge --subnet 172.30.66.0/24 --gateway 172.30.66.1 --opt com.docker.network.bridge.name=br-cowrie cowrie-net
sudo install -d -o ubuntu -g ubuntu /opt/ssh-sentinel
sudo install -m 0644 compose.yaml /opt/ssh-sentinel/compose.yaml
cd /opt/ssh-sentinel
sudo docker pull cowrie/cowrie:latest
sudo docker image inspect cowrie/cowrie:latest --format '{{index .RepoDigests 0}}'
```
Review image version and digest, set `.env` using example with actual private IP and digest. Original version 3.1.8; exact digest was not available in the transcript. Do not publish `.env`. Run `sudo docker compose config` then `sudo docker compose up -d`. Project directory name must be ssh-sentinel for the volume paths. Confirm logs and UID/GID 999, image defaults `logtype=rotating`, JSON enabled, Telnet disabled. Check actual paths and permissions before installing maintenance. Original log directory mode 750 and JSON file mode 640.
```bash
sudo chmod 750 /var/lib/docker/volumes/ssh-sentinel_cowrie-var/_data/log/cowrie
sudo chmod 640 /var/lib/docker/volumes/ssh-sentinel_cowrie-var/_data/log/cowrie/cowrie.json
```
Run maintenance installer from repository directory: `sudo bash scripts/install.sh maintenance`. Inspect timers, journal, and security audit. Do not change Docker parent directory permissions. UID/GID 999 collision must be reviewed; original GID mapped to systemd-journal, journal paths are hidden in service sandbox.

## 6. Validation and public exposure
Follow VALIDATION.md before public exposure. From Kali temporarily authorize TCP/22 for your current public IP /32; test from Arch with disposable fake password and no private key. Confirm original source IP in JSON and firewall counters. Revoke temporary rule. Only after successful checks and explicit decision to expose, authorize TCP/22 from 0.0.0.0/0. No public administrative or metrics ports. To close, revoke that exact public rule. Keep AWS billing alerts and monitor disk. Serial console is the recovery route if Tailscale fails.
