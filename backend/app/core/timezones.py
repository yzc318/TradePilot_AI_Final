from functools import lru_cache
from importlib.resources import files
from zoneinfo import ZoneInfo


@lru_cache(maxsize=128)
def load_timezone(key: str) -> ZoneInfo:
    if not isinstance(key, str) or not key or len(key) > 100:
        raise ValueError("必须提供有效 IANA 时区")
    parts = key.split("/")
    if any(part in {"", ".", ".."} for part in parts) or "\\" in key or ":" in key:
        raise ValueError("必须提供有效 IANA 时区")
    try:
        resource = files("tzdata.zoneinfo").joinpath(*parts)
        with resource.open("rb") as stream:
            return ZoneInfo.from_file(stream, key=key)
    except (OSError, ValueError) as exc:
        raise ValueError("必须提供有效 IANA 时区，如 America/New_York") from exc
