"""Excepciones independientes de la interfaz y la infraestructura."""


class DomainError(ValueError):
    """Indica que un valor incumple una regla propia del dominio."""

    def __init__(self, message: str, *, field: str | None = None) -> None:
        """Conserva el mensaje y, cuando se conoce, el campo que incumple la regla."""
        super().__init__(message)
        self.field = field
