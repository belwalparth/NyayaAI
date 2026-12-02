"""Generate local-only database credentials without printing or replacing existing values."""

from pathlib import Path
import re
import secrets


def configure(path: Path) -> bool:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    keys = ("POSTGRES_USER", "POSTGRES_DB", "POSTGRES_PASSWORD", "DATABASE_URL")
    present = {key: re.findall(rf"^{key}=(.*)$", text, re.MULTILINE) for key in keys}
    if any(len(values) > 1 for values in present.values()):
        raise ValueError("Duplicate database settings; review .env locally. No changes made.")
    nonempty = {key for key, values in present.items() if values and values[0].strip()}
    if nonempty:
        if nonempty == set(keys):
            return False
        raise ValueError("Partial database settings already exist; finish them locally. No values were overwritten.")
    password = secrets.token_hex(24)
    settings = {"POSTGRES_USER": "nyaya", "POSTGRES_DB": "nyaya",
                "POSTGRES_PASSWORD": password,
                "DATABASE_URL": f"postgresql://nyaya:{password}@db:5432/nyaya"}
    for key, value in settings.items():
        if present[key]:
            text = re.sub(rf"^{key}=.*$", f"{key}={value}", text, flags=re.MULTILINE)
        else:
            text = text.rstrip("\r\n") + f"\n{key}={value}\n"
    path.write_text(text.lstrip("\n"), encoding="utf-8")
    return True


if __name__ == "__main__":
    try:
        changed = configure(Path(".env"))
        print("Generated local database settings in ignored .env; no credentials printed."
              if changed else "Existing database settings preserved.")
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
