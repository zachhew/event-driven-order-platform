class DomainError(Exception):
    """Base class for expected business errors."""


class OrderNotFoundError(DomainError):
    def __init__(self, order_id: str) -> None:
        super().__init__(f"Order {order_id} was not found")
        self.order_id = order_id


class InvalidOrderTransitionError(DomainError):
    def __init__(self, current_status: str, target_status: str) -> None:
        super().__init__(f"Cannot transition order from {current_status} to {target_status}")
        self.current_status = current_status
        self.target_status = target_status
