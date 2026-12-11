class ClaimDeskError(Exception):
    # all our errors extend this
    pass


class InvalidClaimError(ClaimDeskError):
    pass


class PolicyViolationError(ClaimDeskError):
    pass


class InvalidReceiptError(ClaimDeskError):
    pass


class DuplicateReceiptError(ClaimDeskError):
    pass


class InvalidTransitionError(ClaimDeskError):
    pass


class BudgetExceededError(ClaimDeskError):
    pass


class NotFoundError(ClaimDeskError):
    pass


class NotAllowedError(ClaimDeskError):
    pass


class StaleClaimError(ClaimDeskError):
    def __init__(self):
        super().__init__("the claim was changed by someone else, reload it")


class BadRequestError(ClaimDeskError):
    pass
