"""Token budget for the external verifier."""


class Budget:
    def __init__(self, ratio: float = 0.14):
        self.ratio = ratio
        self.credit = 0.0

    def earn(self, base_tokens: int) -> None:
        self.credit += self.ratio * max(0, base_tokens)

    def reserve(self, worst_case: int) -> bool:
        if worst_case > self.credit:
            return False
        self.credit -= worst_case
        return True

    def refund(self, reserved: int, used: int) -> None:
        self.credit += max(0, reserved - used)
