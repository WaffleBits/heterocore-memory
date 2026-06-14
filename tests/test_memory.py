import tempfile
import unittest
from pathlib import Path

from heterocore_memory import (
    DecodeMemoryConfig,
    DecodeModel,
    MemoryConfig,
    analyze_decode_case,
    analyze_plan,
    build_decode_sweep,
    kv_bytes_per_token,
)
from heterocore_memory.openram import Macro, render_openram_config, write_openram_configs


PLAN = {
    "schema_version": "heterocore.execution_plan.v1",
    "model": {"name": "test", "operator_count": 1},
    "operators": [
        {
            "id": "linear",
            "target": "digital",
            "dimensions": {"m": 64, "k": 256, "n": 256},
            "estimate": {"weight_bytes": 32768},
        }
    ],
}


class MemoryTests(unittest.TestCase):
    def test_qwen_kv_capacity_matches_grouped_query_shape(self):
        model = DecodeModel()
        self.assertEqual(kv_bytes_per_token(model, 4), 7168)
        self.assertEqual(kv_bytes_per_token(model, 16), 28672)

    def test_selective_decode_reduces_external_read_traffic(self):
        model = DecodeModel()
        config = DecodeMemoryConfig(local_kv_capacity_bytes=0)
        dense = analyze_decode_case(model, config, 8192, 1, 4, 1.0)
        selective = analyze_decode_case(model, config, 8192, 1, 4, 0.25)
        self.assertLess(
            selective["external_bytes_per_output_token"],
            dense["external_bytes_per_output_token"],
        )
        self.assertEqual(selective["dense_read_reduction"], 4.0)
        self.assertGreater(selective["weight_bytes_per_output_token"], 0)
        self.assertIn("modeled_sram_read_hit_rate", selective)

    def test_decode_sweep_covers_context_batch_precision_and_selection(self):
        report = build_decode_sweep(
            contexts=(512, 2048),
            batches=(1, 4),
            precisions=(4, 8),
            selected_fractions=(1.0, 0.25),
        )
        self.assertEqual(len(report["cases"]), 16)
        self.assertEqual(
            report["claim_scope"]["classification"],
            "analytical projection",
        )

    def test_small_buffers_cause_more_dram_traffic(self):
        large = analyze_plan(PLAN, MemoryConfig())
        small = analyze_plan(
            PLAN,
            MemoryConfig(activation_capacity_bytes=1024, output_capacity_bytes=1024),
        )
        self.assertGreater(
            small["summary"]["dram_transfer_bytes"],
            large["summary"]["dram_transfer_bytes"],
        )

    def test_analog_weights_are_resident(self):
        analog_plan = {**PLAN, "operators": [{**PLAN["operators"][0], "target": "analog"}]}
        digital = analyze_plan(PLAN)
        analog = analyze_plan(analog_plan)
        self.assertLess(
            analog["summary"]["dram_transfer_bytes"],
            digital["summary"]["dram_transfer_bytes"],
        )

    def test_openram_config_uses_power_of_two_depth(self):
        rendered = render_openram_config(Macro("test", 1000))
        self.assertIn("num_words = 128", rendered)
        with tempfile.TemporaryDirectory() as directory:
            paths = write_openram_configs(Path(directory), MemoryConfig())
            self.assertEqual(len(paths), 4)
            self.assertTrue(all(path.exists() for path in paths))


if __name__ == "__main__":
    unittest.main()
