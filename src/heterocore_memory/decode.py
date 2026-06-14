"""Analytical KV-cache capacity and per-token traffic sweeps."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class DecodeModel:
    name: str = "Qwen2.5-1.5B-Instruct"
    parameter_count: int = 1_543_714_816
    num_hidden_layers: int = 28
    num_key_value_heads: int = 2
    head_dim: int = 128


@dataclass(frozen=True)
class DecodeMemoryConfig:
    local_kv_capacity_bytes: int = 8 * 1024 * 1024
    weight_bits: int = 4
    external_bandwidth_gbps: float = 896.0
    local_byte_energy_pj: float = 5.0
    external_byte_energy_pj: float = 120.0


def kv_bytes_per_token(model: DecodeModel, bits: int) -> int:
    if bits not in {4, 8, 16}:
        raise ValueError("bits must be 4, 8, or 16")
    scalars = (
        2 * model.num_hidden_layers * model.num_key_value_heads * model.head_dim
    )
    return math.ceil(scalars * bits / 8)


def analyze_decode_case(
    model: DecodeModel,
    config: DecodeMemoryConfig,
    context_tokens: int,
    batch_size: int,
    kv_bits: int,
    selected_fraction: float,
) -> dict:
    if context_tokens <= 0 or batch_size <= 0:
        raise ValueError("context and batch must be positive")
    if not 0 < selected_fraction <= 1:
        raise ValueError("selected_fraction must be within (0, 1]")
    if config.external_bandwidth_gbps <= 0:
        raise ValueError("external bandwidth must be positive")
    if config.weight_bits not in {4, 8, 16}:
        raise ValueError("weight_bits must be 4, 8, or 16")

    bytes_per_token = kv_bytes_per_token(model, kv_bits)
    weight_bytes = math.ceil(model.parameter_count * config.weight_bits / 8)
    weight_bytes_per_output_token = math.ceil(weight_bytes / batch_size)
    capacity_bytes = bytes_per_token * context_tokens * batch_size
    selected_tokens = math.ceil(context_tokens * selected_fraction)
    read_bytes = bytes_per_token * selected_tokens * batch_size
    write_bytes = bytes_per_token * batch_size
    local_resident_bytes = min(capacity_bytes, config.local_kv_capacity_bytes)
    local_fraction = local_resident_bytes / capacity_bytes
    local_read_bytes = round(read_bytes * local_fraction)
    external_read_bytes = read_bytes - local_read_bytes
    external_bytes = (
        weight_bytes_per_output_token + external_read_bytes + write_bytes
    )
    total_read_bytes = weight_bytes_per_output_token + read_bytes
    sram_hit_rate = local_read_bytes / total_read_bytes
    transfer_us = external_bytes / (config.external_bandwidth_gbps * 1e9) * 1e6
    energy_pj = (
        local_read_bytes * config.local_byte_energy_pj
        + external_bytes * config.external_byte_energy_pj
    )

    return {
        "context_tokens": context_tokens,
        "batch_size": batch_size,
        "kv_bits": kv_bits,
        "selected_fraction": selected_fraction,
        "kv_bytes_per_cached_token": bytes_per_token,
        "kv_capacity_bytes": capacity_bytes,
        "selected_kv_read_bytes_per_output_token": read_bytes,
        "kv_write_bytes_per_output_token": write_bytes,
        "weight_bytes_per_output_token": weight_bytes_per_output_token,
        "total_logical_read_bytes_per_output_token": total_read_bytes,
        "local_resident_bytes": local_resident_bytes,
        "local_resident_fraction": round(local_fraction, 8),
        "modeled_sram_read_hit_rate": round(sram_hit_rate, 8),
        "external_bytes_per_output_token": external_bytes,
        "projected_external_transfer_us": round(transfer_us, 6),
        "projected_memory_energy_uj": round(energy_pj / 1_000_000.0, 6),
        "dense_read_reduction": round(1 / selected_fraction, 4),
    }


def build_decode_sweep(
    model: DecodeModel | None = None,
    config: DecodeMemoryConfig | None = None,
    contexts: tuple[int, ...] = (512, 2048, 8192, 32768),
    batches: tuple[int, ...] = (1, 4, 16),
    precisions: tuple[int, ...] = (4, 8, 16),
    selected_fractions: tuple[float, ...] = (1.0, 0.5, 0.25),
) -> dict:
    model = model or DecodeModel()
    config = config or DecodeMemoryConfig()
    cases = [
        analyze_decode_case(model, config, context, batch, bits, fraction)
        for context in contexts
        for batch in batches
        for bits in precisions
        for fraction in selected_fractions
    ]
    return {
        "schema_version": "heterocore.decode_memory.v1",
        "model": asdict(model),
        "config": asdict(config),
        "cases": cases,
        "claim_scope": {
            "classification": "analytical projection",
            "traffic": "logical payload bytes, not measured DRAM transactions",
            "timing": "payload bytes divided by configured peak bandwidth",
            "energy": "configured per-byte scenario model",
        },
    }


def _csv_ints(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in value.split(",") if part)


def _csv_floats(value: str) -> tuple[float, ...]:
    return tuple(float(part) for part in value.split(",") if part)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contexts", default="512,2048,8192,32768")
    parser.add_argument("--batches", default="1,4,16")
    parser.add_argument("--precisions", default="4,8,16")
    parser.add_argument("--selected-fractions", default="1,0.5,0.25")
    parser.add_argument("--local-kv-mib", type=int, default=8)
    parser.add_argument("--weight-bits", type=int, choices=(4, 8, 16), default=4)
    parser.add_argument("--external-bandwidth-gbps", type=float, default=896.0)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results/qwen_decode_memory.json"),
    )
    args = parser.parse_args(argv)

    report = build_decode_sweep(
        config=DecodeMemoryConfig(
            local_kv_capacity_bytes=args.local_kv_mib * 1024 * 1024,
            weight_bits=args.weight_bits,
            external_bandwidth_gbps=args.external_bandwidth_gbps,
        ),
        contexts=_csv_ints(args.contexts),
        batches=_csv_ints(args.batches),
        precisions=_csv_ints(args.precisions),
        selected_fractions=_csv_floats(args.selected_fractions),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(report['cases'])} decode-memory cases to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
