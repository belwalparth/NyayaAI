"""Prepare ignored local app configuration; never print secrets or replace existing values."""

from pathlib import Path
import re
import secrets

from psycopg.conninfo import conninfo_to_dict


def configure(path: Path) -> bool:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    def value(key):
        found = re.findall(rf"^{key}=(.*)$", text, re.MULTILINE)
        if len(found) > 1:
            raise ValueError("Duplicate environment settings; review .env locally.")
        return found[0].strip() if found else ""
    url = value("DATABASE_URL")
    if not url or conninfo_to_dict(url).get("host") not in {"db", "localhost", "127.0.0.1"}:
        raise ValueError("Configure the local database first; this helper does not provision external databases.")
    additions = {"AUTH_DATABASE_URL": url, "BETTER_AUTH_SECRET": secrets.token_urlsafe(48),
                 "API_PROXY_SECRET": secrets.token_urlsafe(48),
                 "BETTER_AUTH_URL": "http://localhost:3000", "BACKEND_URL": "http://127.0.0.1:8000",
                 "GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": ""}
    changed = False
    for key, proposed in additions.items():
        if value(key):
            continue
        if re.search(rf"^{key}=", text, re.MULTILINE):
            if not proposed:
                continue
            text = re.sub(rf"^{key}=.*$", lambda match: f"{key}={proposed}", text, flags=re.MULTILINE)
        else:
            text = text.rstrip() + f"\n{key}={proposed}\n"
        changed = True
    if changed:
        path.write_text(text, encoding="utf-8")
    return changed


if __name__ == "__main__":
    try:
        configure(Path(".env"))
        print("Local app settings ready; no secrets printed. Google OAuth credentials remain user-supplied.")
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
