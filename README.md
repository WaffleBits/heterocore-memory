# HeteroCore Memory

[![CI](https://github.com/WaffleBits/heterocore-memory/actions/workflows/ci.yml/badge.svg)](https://github.com/WaffleBits/heterocore-memory/actions/workflows/ci.yml)

Banked-SRAM hierarchy model and OpenRAM configuration generator for HeteroCore.
It consumes a compiler execution plan and quantifies activation, output, KV
cache, instruction, weight, and DRAM-spill traffic.

> Timing, energy, and bandwidth results are analytical projections. Generated
> OpenRAM files are configurations, not completed or fabricated SRAM macros.

## Quick Start

```bash
pip install -e .
heterocore-memory examples/sample.plan.json \
  -o results/memory_report.json \
  --openram-dir generated/openram
```

Vary capacity and banking:

```bash
heterocore-memory examples/sample.plan.json \
  -o results/constrained.json \
  --activation-kib 64 \
  --output-kib 64 \
  --kv-kib 256 \
  --banks 2
```

The report includes per-operator SRAM bytes, DRAM bytes, transfer cycles, and
energy estimates. Analog-mapped weights are treated as crossbar-resident;
digital weights are charged as external transfers.

## Checked-In Evidence

The full transformer plan in `results/tiny_transformer_memory.json` produces:

| Metric | Result |
| --- | ---: |
| modeled SRAM traffic | 2,392,320 bytes |
| modeled DRAM traffic | 32,768 bytes |
| modeled DRAM fraction | 1.35% |
| projected memory energy | 15.89 uJ |

The digital attention-score operation accounts for the checked-in DRAM
transfer. These numbers are analytical outputs under the default capacities,
banking, latency, and energy assumptions.

The real ONNX transformer plan in
`results/tiny_char_transformer_memory.json` produces 148,928 modeled SRAM
bytes, 8,192 modeled DRAM bytes, a 5.21% DRAM fraction, and 1.73 uJ of
projected memory energy.

## OpenRAM

The generator emits reproducible Python configurations for Sky130, nominal
process conditions, and power-of-two depths:

```bash
python "$OPENRAM_HOME/openram.py" generated/openram/activation_buffer.py
```

OpenRAM and a compatible PDK must be installed separately. See
[ARCHITECTURE.md](ARCHITECTURE.md) for the modeled hierarchy and limitations.

## Reproduce

```bash
python -m unittest discover -s tests
heterocore-memory examples/sample.plan.json \
  -o results/memory_report.json \
  --openram-dir generated/openram
```

## Claim Boundaries

This project can compare capacity, banking, and traffic assumptions. It does
not establish post-layout timing, physical SRAM power, PDK correctness,
fabrication yield, or measured bandwidth.
