"""Work out the real city from an address label, so areas of one city are not counted as separate cities."""
import re

CITIES = (
    "Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad", "Multan", "Peshawar", "Quetta",
    "Gujranwala", "Sialkot", "Hyderabad", "Sargodha", "Bahawalpur", "Sukkur", "Sheikhupura", "Kasur",
    "Gujrat", "Sahiwal", "Okara", "Jhelum", "Abbottabad", "Mardan", "Larkana", "Rahim Yar Khan",
)
_PATTERNS = [(c, re.compile(rf"{c}( cantonment| cantt| city| district| tehsil| division)?( \d{{4,6}})?", re.I))
             for c in CITIES]


def _parts(label: str) -> list[str]:
    return [p.strip() for p in (label or "").split(",") if p.strip()]


def city_from(label: str) -> str:
    """The known city named in the address, or "" if none is. Read from the end of the address."""
    for part in reversed(_parts(label)):
        for city, pattern in _PATTERNS:
            if pattern.fullmatch(part):
                return city
    return ""


def public_label(label: str) -> str:
    """A rough address for people outside the pool: area and city, without house or street."""
    parts, city = _parts(label), city_from(label)
    if not city:
        return ", ".join(parts[-2:])
    first = next(i for i, p in enumerate(parts) if city.lower() in p.lower() and city_from(p) == city)
    area = parts[first - 1] if first else ""
    return f"{area}, {city}" if area and not any(ch.isdigit() for ch in area) else city
