# Memory Architecture

The analytical model represents four logical SRAM roles:

| Macro | Purpose |
| --- | --- |
| activation buffer | input tiles and intermediate activations |
| output buffer | accelerator output tiles |
| KV cache | attention key/value state |
| instruction store | generated accelerator schedule |

Each operator is charged for SRAM traffic, bank-limited transfer cycles, and
DRAM spills. Digital operations also transfer weights; analog operations treat
their programmed weights as resident in the crossbar.

The OpenRAM generator emits one Python configuration per macro using a
power-of-two depth and a 64-bit word. It does not run DRC, LVS, characterization,
or layout locally. Those stages require an OpenRAM installation and PDK.

