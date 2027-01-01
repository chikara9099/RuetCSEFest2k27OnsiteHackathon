from app.contracts.brain import Assessment, CaseView
from app.contracts.city import CityReader


async def assess(case: CaseView, city: CityReader) -> Assessment:
    """TODO(B): read, trace, score, judge close calls, explain."""
    raise NotImplementedError
