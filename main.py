"""
APsystems OpenAPI Client
========================
Retrieve solar production data from the APsystems EMA platform.

Usage:
    python solar_api.py summary
    python solar_api.py hourly [--date YYYY-MM-DD]
    python solar_api.py inverters
    python solar_api.py inverter-energy <inverter_uid> [--date YYYY-MM-DD]

Credentials are loaded from a .env file (see .env.example) or can be
passed via command-line arguments.

API docs: https://file.apsystemsema.com:8083/apsystems/resource/openapi/
          Apsystems_OpenAPI_User_Manual_End_User_EN.pdf

Rate limit: 1000 API calls per month.
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import time
import uuid
from datetime import date

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULT_BASE_URL = "https://api.apsystemsema.com:9282"
SIGNATURE_METHOD = "HmacSHA256"


def load_config(args):
    """Build config dict from .env defaults overridden by CLI args."""
    load_dotenv()
    config = {
        "app_id": args.app_id or os.getenv("APSYSTEMS_APP_ID", ""),
        "app_secret": args.app_secret or os.getenv("APSYSTEMS_APP_SECRET", ""),
        "sid": args.sid or os.getenv("APSYSTEMS_SYSTEM_ID", ""),
        "base_url": (
            args.base_url or os.getenv("APSYSTEMS_BASE_URL", "") or DEFAULT_BASE_URL
        ).rstrip("/"),
    }
    missing = [k for k in ("app_id", "app_secret", "sid") if not config[k]]
    if missing:
        print(
            f"Error: missing credentials: {', '.join(missing)}\n"
            "Set them in .env or pass via --app-id, --app-secret, --sid",
            file=sys.stderr,
        )
        sys.exit(1)
    return config


# ---------------------------------------------------------------------------
# Authentication  (HMAC-SHA256 request signing)
# ---------------------------------------------------------------------------


def build_auth_headers(app_id: str, app_secret: str, path: str, method: str = "GET"):
    """
    Build the signed headers required by the APsystems OpenAPI.

    The string-to-sign is:
        timestamp/nonce/app_id/request_path/METHOD/HmacSHA256

    where request_path is ONLY the last segment of the URL path
    (e.g. "summary", "energy", "inverters").

    Query parameters are NOT included in the signature.
    """
    timestamp_ms = str(int(time.time() * 1000))
    nonce = uuid.uuid4().hex  # 32-char random hex string

    # Sign only the last path segment per the APsystems spec
    last_segment = path.rsplit("/", 1)[-1]

    string_to_sign = "/".join(
        [
            timestamp_ms,
            nonce,
            app_id,
            last_segment,
            method.upper(),
            SIGNATURE_METHOD,
        ]
    )

    signature = base64.b64encode(
        hmac.new(
            app_secret.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).digest()
    ).decode("utf-8")

    return {
        "Content-Type": "application/json",
        "X-CA-AppId": app_id,
        "X-CA-Timestamp": timestamp_ms,
        "X-CA-Nonce": nonce,
        "X-CA-Signature-Method": SIGNATURE_METHOD,
        "X-CA-Signature": signature,
    }


# ---------------------------------------------------------------------------
# API Client
# ---------------------------------------------------------------------------


class APSystemsAPI:
    """Thin wrapper around the APsystems OpenAPI v2 endpoints."""

    def __init__(self, app_id: str, app_secret: str, sid: str, base_url: str):
        self.app_id = app_id
        self.app_secret = app_secret
        self.sid = sid
        self.base_url = base_url

    # -- low-level request helper --

    def _get(self, path: str, params: dict | None = None) -> dict:
        """Make a signed GET request and return the parsed JSON response."""
        url = self.base_url + path
        headers = build_auth_headers(self.app_id, self.app_secret, path)

        resp = requests.get(url, headers=headers, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        if data.get("code") != 0:
            raise APIError(
                f"API returned error code {data.get('code')}: "
                f"{data.get('message', json.dumps(data))}"
            )
        return data

    # -- public endpoint methods --

    def get_summary(self) -> dict:
        """
        Get system energy summary.

        Returns dict with keys: today, month, year, lifetime (all in kWh).
        """
        result = self._get(f"/user/api/v2/systems/summary/{self.sid}")
        return result.get("data", {})

    def get_hourly_energy(self, date_str: str) -> list:
        """
        Get hourly energy production for a specific date.

        Args:
            date_str: Date in YYYY-MM-DD format.

        Returns list of hourly kWh values (one per half-hour or hour slot).
        """
        result = self._get(
            f"/user/api/v2/systems/energy/{self.sid}",
            params={"energy_level": "hourly", "date_range": date_str},
        )
        return result.get("data", [])

    def get_inverters(self) -> dict:
        """
        Get list of ECUs and their attached inverters for this system.

        Returns the raw data dict from the API response.
        """
        result = self._get(f"/user/api/v2/systems/inverters/{self.sid}")
        return result.get("data", {})

    def get_inverter_energy(
        self, uid: str, date_str: str, energy_level: str = "hourly"
    ) -> dict:
        """
        Get per-inverter energy data (AC power, DC channels, time series).

        Args:
            uid: Inverter UID (from get_inverters).
            date_str: Date in YYYY-MM-DD format.
            energy_level: "hourly" (default) or "daily".

        Returns the raw data dict from the API response.
        """
        result = self._get(
            f"/user/api/v2/systems/{self.sid}/devices/inverter/energy/{uid}",
            params={"energy_level": energy_level, "date_range": date_str},
        )
        return result.get("data", {})


class APIError(Exception):
    """Raised when the APsystems API returns a non-zero error code."""


# ---------------------------------------------------------------------------
# CLI Display Helpers
# ---------------------------------------------------------------------------


def print_json(data):
    """Pretty-print any data structure as indented JSON."""
    print(json.dumps(data, indent=2, default=str))


def cmd_summary(api: APSystemsAPI):
    """Display system energy summary."""
    data = api.get_summary()
    print("=== System Energy Summary ===")
    print(f"  Today:    {data.get('today', 'N/A')} kWh")
    print(f"  Month:    {data.get('month', 'N/A')} kWh")
    print(f"  Year:     {data.get('year', 'N/A')} kWh")
    print(f"  Lifetime: {data.get('lifetime', 'N/A')} kWh")
    print()
    print("Raw response:")
    print_json(data)


def cmd_hourly(api: APSystemsAPI, date_str: str):
    """Display hourly energy production for a given date."""
    series = api.get_hourly_energy(date_str)
    print(f"=== Hourly Energy for {date_str} ===")

    if not series:
        print("  No data available for this date.")
        return

    # Display each slot
    for i, val in enumerate(series):
        label = f"  Slot {i:>2d}: "
        if val is not None:
            print(f"{label}{val} kWh")
        else:
            print(f"{label}--")

    # Total
    total = sum(float(v) for v in series if v is not None)
    print(f"\n  Total: {total:.3f} kWh")


def cmd_inverters(api: APSystemsAPI):
    """Display list of inverters in the system."""
    data = api.get_inverters()
    print("=== Inverters ===")

    # The response structure is typically a list of ECUs, each with inverters
    if isinstance(data, list):
        for ecu in data:
            ecu_id = ecu.get("ecu_id", "unknown")
            inverters = ecu.get("inverters", [])
            print(f"\n  ECU: {ecu_id}")
            for inv in inverters:
                uid = inv.get("inverter_id", inv.get("uid", "unknown"))
                inv_type = inv.get("type", inv.get("inverter_type", "unknown"))
                print(f"    Inverter: {uid}  (type: {inv_type})")
    else:
        # Fallback: just dump the structure
        print_json(data)

    print("\nRaw response:")
    print_json(data)


def cmd_inverter_energy(api: APSystemsAPI, uid: str, date_str: str):
    """Display per-inverter energy data."""
    data = api.get_inverter_energy(uid, date_str)
    print(f"=== Inverter {uid} Energy for {date_str} ===")
    print_json(data)


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------


def main():
    # Shared credential arguments inherited by every subcommand
    cred_parser = argparse.ArgumentParser(add_help=False)
    cred_parser.add_argument("--app-id", default="", help="APsystems App ID")
    cred_parser.add_argument("--app-secret", default="", help="APsystems App Secret")
    cred_parser.add_argument("--sid", default="", help="System ID")
    cred_parser.add_argument(
        "--base-url", default="", help=f"API base URL (default: {DEFAULT_BASE_URL})"
    )

    parser = argparse.ArgumentParser(
        description="APsystems OpenAPI Client - Retrieve solar production data",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python solar_api.py summary\n"
            "  python solar_api.py hourly --date 2026-04-02\n"
            "  python solar_api.py inverters\n"
            "  python solar_api.py inverter-energy ABC123 --date 2026-04-02\n"
            "\n"
            "Credentials:\n"
            "  Copy .env.example to .env and fill in your App ID, App Secret,\n"
            "  and System ID. Or pass them via --app-id, --app-secret, --sid.\n"
            "\n"
            "API Rate Limit: 1000 calls/month. Use responsibly.\n"
        ),
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # -- summary --
    subparsers.add_parser(
        "summary",
        parents=[cred_parser],
        help="Show system energy summary (today/month/year/lifetime)",
    )

    # -- hourly --
    p_hourly = subparsers.add_parser(
        "hourly",
        parents=[cred_parser],
        help="Show hourly energy production for a date",
    )
    p_hourly.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="Date in YYYY-MM-DD format (default: today)",
    )

    # -- inverters --
    subparsers.add_parser(
        "inverters",
        parents=[cred_parser],
        help="List inverters in your system",
    )

    # -- inverter-energy --
    p_inv_energy = subparsers.add_parser(
        "inverter-energy",
        parents=[cred_parser],
        help="Show per-inverter energy data",
    )
    p_inv_energy.add_argument("uid", help="Inverter UID (from 'inverters' command)")
    p_inv_energy.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="Date in YYYY-MM-DD format (default: today)",
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    config = load_config(args)
    api = APSystemsAPI(
        app_id=config["app_id"],
        app_secret=config["app_secret"],
        sid=config["sid"],
        base_url=config["base_url"],
    )

    try:
        if args.command == "summary":
            cmd_summary(api)
        elif args.command == "hourly":
            cmd_hourly(api, args.date)
        elif args.command == "inverters":
            cmd_inverters(api)
        elif args.command == "inverter-energy":
            cmd_inverter_energy(api, args.uid, args.date)
    except APIError as e:
        print(f"API Error: {e}", file=sys.stderr)
        sys.exit(1)
    except requests.exceptions.ConnectionError:
        print(
            f"Connection error: could not reach {config['base_url']}\n"
            "Check your internet connection and base URL.",
            file=sys.stderr,
        )
        sys.exit(1)
    except requests.exceptions.HTTPError as e:
        print(f"HTTP Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
