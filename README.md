# APsystems EMA API Client

A command-line tool to retrieve solar production data from the [APsystems EMA](https://www.apsystemsema.com) platform via their OpenAPI.

## Features

- System energy summary (today / month / year / lifetime)
- Hourly energy production for any date
- List ECUs and inverters
- Per-inverter energy data (AC power, DC channels, time series)

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip
- APsystems OpenAPI credentials (App ID, App Secret, System ID)

## Setup

```bash
# Clone the repository
git clone https://github.com/<your-user>/apsystems-ema-api.git
cd apsystems-ema-api

# Install dependencies
uv sync

# Configure credentials
cp .env.example .env
# Edit .env with your App ID, App Secret, and System ID
```

To obtain credentials:

1. Log in to <https://www.apsystemsema.com/ema/index.action> (or open the EMA App → Settings → OpenAPI Service)
2. Enable the OpenAPI Service
3. Copy the App ID, App Secret, and System ID

## Usage

```bash
# Show system energy summary
uv run python main.py summary

# Show hourly energy for a specific date
uv run python main.py hourly --date 2026-04-15

# List inverters in your system
uv run python main.py inverters

# Show per-inverter energy data
uv run python main.py inverter-energy <INVERTER_UID> --date 2026-04-15
```

Credentials can also be passed directly:

```bash
uv run python main.py summary --app-id YOUR_ID --app-secret YOUR_SECRET --sid YOUR_SID
```

## API Rate Limit

The APsystems OpenAPI allows **1,000 calls per month**. Use responsibly.
