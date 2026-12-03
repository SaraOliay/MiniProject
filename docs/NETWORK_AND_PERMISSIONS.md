# US-14 / PR-19 — Network and Permissions

**Author:** Fatemeh Alborzi  
**US:** US-14 / PR-19  
**Branch:** `docs/US-14-PR-19-network-permissions`  
**Date:** December 12, 2026

---

## Overview

When we run the pipeline in Docker, we need to:
1. Keep the database **secure** (not exposed to the internet)
2. Keep **file permissions** correct (not running as root)
3. **Network** containers so they can talk to each other

This document checks all three.

---

## Part 1: Docker Networking

### How Containers Talk to Each Other

In `docker-compose.yml`, we define a service called `db` (PostgreSQL). The pipeline container needs to connect to it.

✅ **Correct:**
```yaml
services:
  db:
image: postgres:14
environment:
POSTGRES_DB: traffic_db
POSTGRES_USER: traffic_user
POSTGRES_PASSWORD: traffic_password
  
  pipeline:
image: traffic-violations-pipeline
environment:
DB_HOST: db        # <-- Use service name, not localhost
DB_PORT: 5432
DB_NAME: traffic_db
DB_USER: traffic_user
DB_PASSWORD: traffic_password
