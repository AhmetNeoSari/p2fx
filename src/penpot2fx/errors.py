"""Exit codes and user-facing error types (SPEC 7)."""

from enum import IntEnum


class ExitCode(IntEnum):
    OK = 0
    USER_ERROR = 1
    WARNINGS = 2  # only with --strict
    INTERNAL_ERROR = 3


class P2fxError(Exception):
    """An error the user can fix. The message is Turkish and says what to do."""

    exit_code: ExitCode = ExitCode.USER_ERROR


class NotImplementedYetError(P2fxError):
    """The command arrives in a later stage."""

    exit_code = ExitCode.INTERNAL_ERROR

    def __init__(self, command: str, stage: int) -> None:
        super().__init__(f"'{command}' komutu henüz uygulanmadı (Stage {stage}).")
        self.command = command
        self.stage = stage


class PenpotFormatError(P2fxError):
    """The input is not a readable .penpot package. The message names the entry."""
