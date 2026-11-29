# Sentinel Exporter — AWS EC2

A lightweight Python-based Prometheus exporter designed to collect SSH Sentinel metrics from a remote AWS EC2 instance and integrate them into the Network Supervisor dashboard.

## Purpose

Deploying the SSH honeypot on an external VPS provides an additional layer of isolation from the local infrastructure and bypasses inbound connectivity limitations imposed by ISPs using CGNAT.

Metrics are collected remotely through Tailscale, allowing Prometheus and Grafana to monitor the VPS without publicly exposing the metrics endpoint.

## Files

- `sentinel-exporter.py` — Collects and exposes SSH Sentinel metrics through an HTTP endpoint compatible with Prometheus.
- `sentinel-exporter.service` — Systemd service responsible for running the exporter automatically in the background.

## Architecture

**AWS EC2 → Sentinel Exporter → Tailscale → Prometheus → Grafana**

## Requirements

- AWS EC2 instance running Linux
- Python 3
- Systemd
- Tailscale
- Prometheus and Grafana
