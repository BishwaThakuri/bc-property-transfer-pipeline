import re

from pipeline import PROVINCE

UNREPORTED = "Unknown"


def district_label(geography: str) -> str:
    if geography == UNREPORTED:
        return "District not reported"
    return re.sub(r"^\d+\s+-\s+", "", geography)


def geography_options(geographies) -> list[str]:
    districts = (name for name in geographies if name not in {PROVINCE, UNREPORTED})
    return [PROVINCE, *sorted(districts, key=lambda name: district_label(name).casefold())]


def buyer_share(buyers: int | None, total: int | None) -> float | None:
    if buyers is None or total is None or total <= 0 or buyers < 0 or buyers > total:
        return None
    return buyers / total


def period_share(buyers: list[int | None], totals: list[int | None]) -> float | None:
    if not buyers or len(buyers) != len(totals):
        return None
    for count, total in zip(buyers, totals):
        if count is None or total is None or not 0 <= count <= total:
            return None
    return buyer_share(sum(buyers), sum(totals))
