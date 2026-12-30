"""Errors the CLI knows how to show to the user."""


class OptimizerError(Exception):
    """Base class. The CLI prints the message and returns to the menu."""


class ConfigError(OptimizerError):
    """A setting in .env is missing or wrong."""


class LLMRequestError(OptimizerError):
    """The LLM service could not be reached or refused the request."""


class InvalidLLMResponse(OptimizerError):
    """The LLM answered, but the answer breaks our rules."""
