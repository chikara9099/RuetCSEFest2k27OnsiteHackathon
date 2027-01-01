from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.city import Bank


async def view_case(session: AsyncSession, case_id: UUID, bank: Bank) -> dict[str, Any] | None:
    """What this bank may see of a case, or None if the case does not concern it (PLAN.md, section 10). TODO(C)."""
    raise NotImplementedError
