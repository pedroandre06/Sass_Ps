class AppError(Exception):
    """Erro de regra de negócio, devolvido ao cliente como {code, message, ...}."""

    def __init__(self, status: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra


def not_found(what: str = "Registro") -> AppError:
    return AppError(404, "not_found", f"{what} não encontrado.")


def forbidden(message: str = "Seu perfil não tem acesso a esta área.") -> AppError:
    return AppError(403, "forbidden", message)
