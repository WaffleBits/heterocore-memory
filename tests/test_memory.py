import tempfile
import unittest
from pathlib import Path

from heterocore_memory import MemoryConfig, analyze_plan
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

