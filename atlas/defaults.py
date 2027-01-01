"""Shared desktop and browser profile defaults."""

from pathlib import Path

DEFAULTS = dict(
    root=str(Path.home() / "Zotero"),
    style="Atlantic",
    master="",
    endpoint="http://127.0.0.1:11434/v1",
    model="",
    auto=False,
    daily=False,
    lookup=False,
    Core="quantum chemistry, electronic structure, protein model, protein language, protein structure, quantum simulation, variational quantum",
    Adjacent="transformer, diffusion model, geometric learning, molecular dynamics, representation learning, quantum algorithm",
    Explore="optimization, generalization, reasoning, sampling, attention, scientific computing",
)
