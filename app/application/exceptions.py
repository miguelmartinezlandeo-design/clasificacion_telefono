"""Errores de Application que no dependen de la interfaz HTTP."""


class CustomerNotFoundError(LookupError):
    """Indica que no existe la ficha solicitada para una consulta."""

