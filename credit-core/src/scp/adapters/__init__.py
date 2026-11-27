import importlib

from scp.adapters.base import Adapters
from scp.adapters.mock import MockBureau, MockTax
from scp.config import settings


def get_adapters():
    if settings.adapters_factory:
        module_name, _, func_name = settings.adapters_factory.partition(":")
        factory = getattr(importlib.import_module(module_name), func_name)
        return factory()
    return Adapters(bureau=MockBureau(), tax=MockTax())
