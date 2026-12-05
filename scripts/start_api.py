"""Production entrypoint: validated server configuration, no extraction or indexing."""

from collections.abc import Mapping
import os
import re


def runtime_options(env: Mapping[str, str]) -> tuple[int, str]:
    for name in ("DATABASE_URL", "OPENAI_API_KEY", "API_PROXY_SECRET"):
        if not env.get(name, "").strip():
            raise ValueError(f"Set {name} before starting the production API.")
    try:
        port = int(env.get("PORT", "10000"))
    except ValueError as exc:
        raise ValueError("PORT must be an integer between 1 and 65535.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("PORT must be an integer between 1 and 65535.")
    hosts = env.get("API_ALLOWED_HOSTS", "").strip()
    if not hosts:
        hostname = env.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
        if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?", hostname):
            raise ValueError("Set API_ALLOWED_HOSTS or provide Render's external hostname.")
        hosts = hostname
    entries = [h.strip() for h in hosts.split(",")]
    if any(not h or "*" in h or "://" in h or "/" in h for h in entries):
        raise ValueError("API_ALLOWED_HOSTS must contain explicit hostnames without URL prefixes.")
    # Allow local process health probes as well as the external service hostname.
    return port, ",".join(dict.fromkeys([*entries, "localhost", "127.0.0.1", "[::1]"]))


def main() -> None:
    import uvicorn

    try:
        port, hosts = runtime_options(os.environ)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    os.environ["API_ALLOWED_HOSTS"] = hosts
    uvicorn.run("backend.api.app:app", host="0.0.0.0", port=port,
                workers=1, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
