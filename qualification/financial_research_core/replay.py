"""Fixed subprocess entry point; accepts only a bounded synthetic request."""
import sys
from .contracts import closed, decimal_wire, sha
from .core import decode_canonical, generate, require
from .fixture import make_config, run_fixture


def main():
    raw = sys.stdin.buffer.read(8193)
    require(len(raw) <= 8192, "REQUEST_BOUND")
    v = closed(decode_canonical(raw), "scenario seed count capital cost fast slow spec")
    sha(v["spec"])
    ds = generate(v["scenario"], v["seed"], v["count"])
    cfg = make_config(ds, decimal_wire(v["capital"]), decimal_wire(v["cost"]),
                      v["fast"], v["slow"])
    require(cfg.sha256 == v["spec"], "SPEC_MISMATCH")
    print(run_fixture(cfg, ds).sha256)


if __name__ == "__main__":
    main()
