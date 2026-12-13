"""One-shot validated value construction for the closed Music Core contract.

A frozen dataclass's generated __init__ and __setstate__ can otherwise rewrite
an existing value. The metaclass allocates a fresh object and invokes the
captured validator/initializer only on that object. Public initialization and
state restoration never write. This is a trusted Python API boundary, not a
sandbox against object.__setattr__, object.__new__, class/module monkeypatching,
slot descriptors, closure inspection or arbitrary pickle execution.
"""
from dataclasses import dataclass, fields
from .errors import CoreError


def _contract_factory():
    # Registration happens at module import. Construction never mutates this
    # table and each call owns its unpublished object; no shared instance lock.
    constructors = {}

    class ContractMeta(type):
        def __call__(cls, *args, **kwargs):
            init = constructors.get(cls)
            if init is None:
                raise CoreError("CONTRACT_TYPE_REFUSED")
            value = object.__new__(cls)
            if kwargs:
                init(value, *args, **kwargs)
            else:
                n = len(args)
                if n == 2:
                    init(value, args[0], args[1])
                elif n == 3:
                    init(value, args[0], args[1], args[2])
                elif n == 1:
                    init(value, args[0])
                else:
                    init(value, *args)
            return value

    def deny(self, *args, **kwargs):
        raise CoreError("CONTRACT_IMMUTABLE")

    def copy(self):
        return self

    def deepcopy(self, memo):
        memo[id(self)] = self
        return self

    def reduce(self, protocol=0):
        # Trusted pickle only; reconstruction runs the actual constructor,
        # not dataclass's generated state restoration.
        return type(self), tuple(getattr(self, f.name) for f in fields(self))

    def sealed_dataclass(cls):
        cls = dataclass(frozen=True, slots=True)(cls)
        constructors[cls] = cls.__init__
        cls.__init__ = deny
        cls.__new__ = staticmethod(deny)
        cls.__setstate__ = deny
        cls.__copy__ = copy
        cls.__deepcopy__ = deepcopy
        cls.__reduce__ = reduce
        cls.__reduce_ex__ = reduce
        return cls

    return ContractMeta, sealed_dataclass


ContractMeta, sealed_dataclass = _contract_factory()
