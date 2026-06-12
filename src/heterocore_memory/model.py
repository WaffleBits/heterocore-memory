from __future__ import annotations

from dataclasses import asdict, dataclass
from math import ceil


@dataclass(frozen=True)
class MemoryConfig:
    activation_capacity_bytes: int = 512 * 1024
    output_capacity_bytes: int = 512 * 1024
    kv_capacity_bytes: int = 2 * 1024 * 1024
    instruction_capacity_bytes: int = 16 * 1024
    banks: int = 4
    word_bytes: int = 8
    access_latency_cycles: int = 2
    sram_byte_energy_pj: float = 5.0
    dram_byte_energy_pj: float = 120.0

    def to_dict(self) -> dict:
        return asdict(self)


def operator_memory(op: dict, config: MemoryConfig) -> dict:
    dimensions = op["dimensions"]
    m, k, n = dimensions["m"], dimensions["k"], dimensions["n"]
    input_bytes = m * k * 2
    output_bytes = m * n * 2
    weight_bytes = int(op.get("estimate", {}).get("weight_bytes", 0))
    weight_transfer_bytes = 0 if op["target"] == "analog" else weight_bytes
    kv_bytes = output_bytes * 2 if "attention" in op["id"] or op["id"].startswith(("k_", "v_")) else 0

    activation_spill = max(0, input_bytes - config.activation_capacity_bytes)
    output_spill = max(0, output_bytes - config.output_capacity_bytes)
    kv_spill = max(0, kv_bytes - config.kv_capacity_bytes)
    dram_bytes = activation_spill + output_spill + kv_spill + weight_transfer_bytes
    sram_bytes = input_bytes + output_bytes + kv_bytes
    bytes_per_cycle = config.banks * config.word_bytes
    transfer_cycles = ceil(sram_bytes / bytes_per_cycle) * config.access_latency_cycles
    dram_cycles = ceil(dram_bytes / config.word_bytes) * 20 if dram_bytes else 0

    return {
        "id": op["id"],
        "target": op["target"],
        "input_bytes": input_bytes,
        "output_bytes": output_bytes,
        "kv_bytes": kv_bytes,
        "resident_weight_bytes": weight_bytes if op["target"] == "analog" else 0,
        "dram_transfer_bytes": dram_bytes,
        "sram_transfer_bytes": sram_bytes,
        "memory_cycles": transfer_cycles + dram_cycles,
        "estimated_memory_energy_pj": round(
            sram_bytes * config.sram_byte_energy_pj
            + dram_bytes * config.dram_byte_energy_pj,
            3,
        ),
    }


def analyze_plan(plan: dict, config: MemoryConfig | None = None) -> dict:
    config = config or MemoryConfig()
    operators = [operator_memory(op, config) for op in plan["operators"]]
    total_sram = sum(op["sram_transfer_bytes"] for op in operators)
    total_dram = sum(op["dram_transfer_bytes"] for op in operators)
    total_energy = sum(op["estimated_memory_energy_pj"] for op in operators)
    return {
        "schema_version": "heterocore.memory_report.v1",
        "source_schema_version": plan["schema_version"],
        "model": plan["model"],
        "config": config.to_dict(),
        "summary": {
            "sram_transfer_bytes": total_sram,
            "dram_transfer_bytes": total_dram,
            "dram_fraction": round(total_dram / max(total_sram + total_dram, 1), 6),
            "memory_cycles": sum(op["memory_cycles"] for op in operators),
            "estimated_memory_energy_uj": round(total_energy / 1_000_000.0, 6),
        },
        "operators": operators,
        "claim_scope": {
            "classification": "analytical projection",
            "measured_hardware": False,
        },
    }

