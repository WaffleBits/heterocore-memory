from __future__ import annotations

import argparse
import json
from pathlib import Path

from .model import MemoryConfig, analyze_plan
from .openram import write_openram_configs


def kib(value: int) -> int:
    return value * 1024


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze HeteroCore SRAM traffic.")
    parser.add_argument("plan", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--openram-dir", type=Path)
    parser.add_argument("--activation-kib", type=int, default=512)
    parser.add_argument("--output-kib", type=int, default=512)
    parser.add_argument("--kv-kib", type=int, default=2048)
    parser.add_argument("--banks", type=int, default=4)
    args = parser.parse_args()

    config = MemoryConfig(
        activation_capacity_bytes=kib(args.activation_kib),
        output_capacity_bytes=kib(args.output_kib),
        kv_capacity_bytes=kib(args.kv_kib),
        banks=args.banks,
    )
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    report = analyze_plan(plan, config)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.openram_dir:
        paths = write_openram_configs(args.openram_dir, config)
        print(f"generated {len(paths)} OpenRAM configurations")
    summary = report["summary"]
    print(
        f"dram_fraction={summary['dram_fraction']:.1%}, "
        f"memory_cycles={summary['memory_cycles']}, output={args.output}"
    )


if __name__ == "__main__":
    main()

