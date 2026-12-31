"""Excepciones independientes de la interfaz y la infraestructura."""


class DomainError(ValueError):
    """Indica que un valor incumple una regla propia del dominio."""
