"""Business errors shown to users in plain language.

A service raises one of these when the user can do something about it. The
screen shows ``error.message`` as it is. Add new types here; do not create a
second errors module.
"""


class BusinessError(Exception):
    """Base for every error a user is shown."""

    default_message = "Something went wrong."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class InvalidInput(BusinessError):
    default_message = "Some of the details entered are not valid."


class NotFound(BusinessError):
    default_message = "The record was not found."


class NotAllowed(BusinessError):
    default_message = "Only an administrator can do this."


class LoginFailed(BusinessError):
    default_message = "Wrong username or password."


class AccountLocked(BusinessError):
    default_message = (
        "This account is locked after 5 wrong passwords. "
        "Ask an administrator to unlock it."
    )


class AccountInactive(BusinessError):
    default_message = "This account is switched off. Ask an administrator."


class SendFailed(BusinessError):
    """A message could not be sent, for example with no internet."""


class ConfirmationNeeded(BusinessError):
    """Nothing was saved: ask the user about each warning (the default is No),
    then call again with confirmed=True."""

    default_message = "Please confirm before saving."

    def __init__(self, warnings: tuple[str, ...]) -> None:
        self.warnings = warnings
        super().__init__(" ".join(warnings) or None)
