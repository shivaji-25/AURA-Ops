from __future__ import annotations

from .base import BehavioralInvariantDef
from .definitions import VERIFIED_CINEBOOK_INVARIANTS


class InvariantRegistry:
    """Validated registry of versioned, declarative behavioral invariants."""

    def __init__(self, definitions: list[BehavioralInvariantDef] | None = None) -> None:
        self._by_code: dict[str, BehavioralInvariantDef] = {}
        items = definitions if definitions is not None else list(VERIFIED_CINEBOOK_INVARIANTS)
        for item in items:
            self.register(item)

    def register(self, invariant: BehavioralInvariantDef) -> None:
        invariant.validate()
        if invariant.invariant_code in self._by_code:
            raise ValueError(f"Duplicate invariant_code '{invariant.invariant_code}'.")
        self._by_code[invariant.invariant_code] = invariant

    def get(self, invariant_code: str) -> BehavioralInvariantDef | None:
        return self._by_code.get(invariant_code)

    def list_all(self, *, enabled_only: bool = False) -> list[BehavioralInvariantDef]:
        items = list(self._by_code.values())
        if enabled_only:
            items = [x for x in items if x.is_enabled]
        return items

    def list_by_service(self, service_name: str) -> list[BehavioralInvariantDef]:
        return [
            x
            for x in self._by_code.values()
            if x.primary_service == service_name or service_name in x.related_services
        ]
