"""CapabilityContract V2 (MM-01-FIX F2-F5).

* Keyed by ``operation``, not by capability (F4).
* Models are listed in ``allowed_models``; one model may serve several
  operations and ``model_id`` is never the operation name (F5).
* Inputs are typed slots with a role and exact cardinality (F2).
* The text instruction is separate from media inputs (F3).
* ``EXTERNAL`` is always denied in MM-01-FIX, whatever else holds.

The offline V2 registry reuses the existing ``Registry``/``ModelSpec`` types;
the production ``CATALOG`` is not touched.
"""
from dataclasses import dataclass
from enum import Enum

from apps.ai_core.provider_registry import Capability as C, Modality as M

from .errors import ContractViolation, ExternalDispatchDenied
from .pricing import PricingUnit as U
from .rights import Purpose

MAX_TOTAL_INPUTS = 8


class ExecutionClass(str, Enum):
    LOCAL_SYNTHETIC = "local_synthetic"
    LOCAL_PROCESSING = "local_processing"
    EXTERNAL = "external"


class InstructionMode(str, Enum):
    NONE = "none"
    OPTIONAL = "optional"
    REQUIRED = "required"


@dataclass(frozen=True)
class InstructionPolicy:
    mode: InstructionMode
    max_bytes: int = 4096


@dataclass(frozen=True)
class InputSlot:
    role: str
    modality: M
    min_count: int
    max_count: int
    ordered: bool = True


@dataclass(frozen=True)
class OutputSlot:
    role: str
    modality: M
    max_count: int = 1


@dataclass(frozen=True)
class ParamSpec:
    name: str
    kind: type            # int, str or bool
    minimum: int = 0
    maximum: int = 0      # for str: max UTF-8 bytes


def _role(value):
    return type(value) is str and 0 < len(value) <= 32 and value.isascii() and value.isidentifier()


@dataclass(frozen=True)
class CapabilityContract:
    operation: str
    contract_version: int
    capability: C
    inputs: tuple
    instruction: InstructionPolicy
    outputs: tuple
    execution_class: ExecutionClass
    pricing_units: frozenset
    rights_purpose: Purpose | None
    voice_required: bool
    resource_class: str
    allowed_models: frozenset
    parameters: tuple = ()

    def __post_init__(self):
        if not _role(self.operation) or type(self.contract_version) is not int or self.contract_version < 1:
            raise ContractViolation("invalid contract identity")
        if type(self.capability) is not C or type(self.execution_class) is not ExecutionClass:
            raise ContractViolation(f"{self.operation}: invalid capability or execution class")
        if type(self.instruction) is not InstructionPolicy or type(self.instruction.mode) is not InstructionMode:
            raise ContractViolation(f"{self.operation}: invalid instruction policy")
        if type(self.instruction.max_bytes) is not int or not 0 <= self.instruction.max_bytes <= 4096:
            raise ContractViolation("invalid instruction bound")
        if self.instruction.mode is InstructionMode.REQUIRED and self.instruction.max_bytes == 0:
            raise ContractViolation("required instruction must have capacity")
        if type(self.inputs) is not tuple or not all(type(s) is InputSlot for s in self.inputs):
            raise ContractViolation("invalid input slots")
        roles = [s.role for s in self.inputs]
        if not all(map(_role, roles)) or len(set(roles)) != len(roles):
            raise ContractViolation(f"{self.operation}: invalid input slots")
        for slot in self.inputs:
            if (type(slot.modality) is not M or type(slot.min_count) is not int
                    or type(slot.max_count) is not int or not 0 <= slot.min_count <= slot.max_count
                    or slot.max_count < 1 or type(slot.ordered) is not bool):
                raise ContractViolation(f"{self.operation}: invalid cardinality for {slot.role}")
        if sum(s.max_count for s in self.inputs) > MAX_TOTAL_INPUTS:
            raise ContractViolation(f"{self.operation}: too many inputs")
        if not self.inputs and self.instruction.mode is not InstructionMode.REQUIRED and not self.parameters:
            raise ContractViolation(f"{self.operation}: a contract needs some input")
        if (type(self.outputs) is not tuple or not self.outputs
                or not all(type(o) is OutputSlot and type(o.modality) is M and _role(o.role)
                           and type(o.max_count) is int and 1 <= o.max_count <= MAX_TOTAL_INPUTS
                           for o in self.outputs)
                or len({o.role for o in self.outputs}) != len(self.outputs)
                or sum(o.max_count for o in self.outputs) > MAX_TOTAL_INPUTS):
            raise ContractViolation(f"{self.operation}: invalid outputs")
        if (type(self.pricing_units) is not frozenset or not self.pricing_units
                or not all(type(u) is U for u in self.pricing_units)):
            raise ContractViolation(f"{self.operation}: invalid pricing units")
        if self.rights_purpose is not None and type(self.rights_purpose) is not Purpose:
            raise ContractViolation(f"{self.operation}: invalid rights purpose")
        if type(self.voice_required) is not bool or not _role(self.resource_class):
            raise ContractViolation("invalid voice or resource policy")
        if type(self.allowed_models) is not frozenset or not self.allowed_models or not all(
                type(pair) is tuple and len(pair) == 2 and all(
                    type(x) is str and 0 < len(x) <= 100 and x.isascii() and x.isprintable()
                    and x == x.strip() for x in pair) for pair in self.allowed_models):
            raise ContractViolation(f"{self.operation}: allowed models required")
        if type(self.parameters) is not tuple:
            raise ContractViolation("invalid parameter specs")
        names = set()
        for spec in self.parameters:
            if (type(spec) is not ParamSpec or not _role(spec.name) or spec.name in names
                    or spec.kind not in (int, str, bool) or type(spec.minimum) is not int
                    or type(spec.maximum) is not int or spec.minimum > spec.maximum
                    or (spec.kind is str and not 1 <= spec.maximum <= 4096)):
                raise ContractViolation(f"{self.operation}: invalid parameter spec")
            names.add(spec.name)

    @property
    def input_modalities(self):
        mods = {s.modality for s in self.inputs}
        if self.instruction.mode is not InstructionMode.NONE:
            mods.add(M.TEXT)
        return frozenset(mods)

    @property
    def output_modalities(self):
        return frozenset(o.modality for o in self.outputs)


def assert_dispatch_allowed(contract):
    """Gate called before any resolution: external transport is never allowed."""
    if type(contract) is not CapabilityContract:
        raise ContractViolation("contract required")
    if contract.execution_class is ExecutionClass.EXTERNAL:
        raise ExternalDispatchDenied("external dispatch is not authorized in MM-01-FIX")
    if contract.execution_class is not ExecutionClass.LOCAL_SYNTHETIC:
        # LOCAL_PROCESSING needs a real, separately authorized processor.
        raise ExternalDispatchDenied("only synthetic local execution is available")
    return contract
