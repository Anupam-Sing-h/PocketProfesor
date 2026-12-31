"""Check DNS, TCP and HTTPS reachability for an explicitly selected hostname."""

import argparse
import socket

import dns.resolver
import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="Hostname approved for this check")
    parser.add_argument("--live", action="store_true", required=True, help="Enable network requests")
    args = parser.parse_args()
    url = httpx.URL(scheme="https", host=args.host)

    try:
        answer = dns.resolver.resolve(url.host, "A", lifetime=5)
        print(f"DNS returned {len(answer)} IPv4 addresses.")
        with socket.create_connection((url.host, 443), timeout=5):
            print("TCP port 443 is reachable.")
        response = httpx.get(url, timeout=5, trust_env=False)
        print(f"HTTPS returned status {response.status_code}.")
    except (dns.exception.DNSException, OSError, httpx.HTTPError) as error:
        parser.exit(1, f"Connection check failed ({type(error).__name__}).\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
