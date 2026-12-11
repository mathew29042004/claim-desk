from typing import Annotated

from fastapi import APIRouter, Query, Request

from claimdesk.api.deps import CurrentFinance, Repository
from claimdesk.api.schemas import BudgetOut

router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.get("")
def list_budgets(
    request: Request,
    finance: CurrentFinance,
    repo: Repository,
    month: Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")] = None,
) -> list[BudgetOut]:
    # month looks like 2026-12, the default is this month
    if month:
        year, number = int(month[:4]), int(month[5:])
    else:
        today = request.app.state.today()
        year, number = today.year, today.month
    return [BudgetOut.build(budget) for budget in repo.get_budgets(year, number)]
