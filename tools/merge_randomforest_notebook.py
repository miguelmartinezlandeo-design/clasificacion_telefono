"""Merge the feature notebook cells with the current main version safely."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import tempfile
from pathlib import Path

import nbformat


REPO = Path(__file__).resolve().parents[1]
NOTEBOOK = REPO / "randomforest.ipynb"
OURS_REF = "feature/clientealerta-web-demo"
MAIN_REF = "origin/main"
SHARED_OUTPUT_IDS = {
    "a51d7c40",
    "4eb4ff05",
    "codigo_ajuste_pipeline_random_forest",
}


def read_ref(ref: str):
    raw = subprocess.check_output(
        ["git", "show", f"{ref}:randomforest.ipynb"], cwd=REPO
    ).decode("utf-8")
    notebook = nbformat.reads(raw, as_version=4)
    nbformat.validate(notebook)
    return notebook


def cells_by_id(notebook, label: str):
    result = {}
    for cell in notebook.cells:
        cell_id = cell.get("id")
        if not cell_id:
            raise ValueError(f"{label}: celda sin ID")
        if cell_id in result:
            raise ValueError(f"{label}: ID duplicado {cell_id}")
        result[cell_id] = cell
    return result


main = read_ref(MAIN_REF)
ours = read_ref(OURS_REF)
main_cells = cells_by_id(main, MAIN_REF)
ours_cells = cells_by_id(ours, OURS_REF)

if len(ours.cells) != 171:
    raise ValueError(f"Se esperaban 171 celdas; se encontraron {len(ours.cells)}")

extra_ids = set(ours_cells) - set(main_cells)
if len(extra_ids) != 38:
    raise ValueError(f"Se esperaban 38 celdas exclusivas; se encontraron {len(extra_ids)}")

missing_shared = SHARED_OUTPUT_IDS - (set(ours_cells) & set(main_cells))
if missing_shared:
    raise ValueError(f"Faltan celdas compartidas: {sorted(missing_shared)}")

merged = copy.deepcopy(ours)
merged_cells = cells_by_id(merged, "resultado")
for cell_id in SHARED_OUTPUT_IDS:
    merged_cells[cell_id].outputs = copy.deepcopy(main_cells[cell_id].outputs)
    merged_cells[cell_id].execution_count = main_cells[cell_id].execution_count

if len(merged.cells) != 171 or len(cells_by_id(merged, "resultado")) != 171:
    raise ValueError("El resultado no conserva 171 celdas únicas")
if not extra_ids.issubset(cells_by_id(merged, "resultado")):
    raise ValueError("Se perdieron celdas exclusivas de la rama de trabajo")

for cell_id in SHARED_OUTPUT_IDS:
    if merged_cells[cell_id].outputs != main_cells[cell_id].outputs:
        raise ValueError(f"No se conservaron los outputs de {cell_id}")
    if merged_cells[cell_id].execution_count != main_cells[cell_id].execution_count:
        raise ValueError(f"No se conservó execution_count de {cell_id}")

nbformat.validate(merged)
serialized = nbformat.writes(merged)
nbformat.validate(nbformat.reads(serialized, as_version=4))

fd, temp_name = tempfile.mkstemp(dir=NOTEBOOK.parent, suffix=".ipynb.tmp")
try:
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(serialized)
        stream.write("\n")
    os.replace(temp_name, NOTEBOOK)
except Exception:
    try:
        os.unlink(temp_name)
    except FileNotFoundError:
        pass
    raise

print("Notebook validado y actualizado")
print(f"Celdas: {len(merged.cells)}; exclusivas integradas: {len(extra_ids)}")
print(f"Outputs y execution_count conservados desde {MAIN_REF}: {sorted(SHARED_OUTPUT_IDS)}")
