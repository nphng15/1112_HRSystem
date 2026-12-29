"""Rebuild the selected voice checkpoint from the trusted ConfidenceSFT workspace."""
import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.inference.confidence import audio_levels


def export(root, dest):
    if dest.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Keep weights outside the repository")
    src = root / "ConfidenceSFT"
    sys.path.insert(0, str(src))
    from conf_eval import level_of, load_labels, load_tiers
    from conf_prompt import prompt_text

    results = src / "results"
    with (results / "voice_feats/egemaps.csv").open() as stream:
        rows = csv.reader(stream)
        columns = next(rows)[1:]
        features = {r[0]: np.array(r[1:], float) for r in rows}
    labels = load_labels("train")
    cuts, _ = load_tiers()
    x = np.stack([features[k] for k in sorted(labels)])
    y = torch.tensor([level_of(labels[k], cuts) for k in sorted(labels)])
    mean, std = np.nanmean(x, 0), np.nanstd(x, 0, ddof=1)
    std[~np.isfinite(std) | (std == 0)] = 1
    data = torch.tensor(np.nan_to_num((x - mean) / std), dtype=torch.float32)
    torch.manual_seed(0)
    torch.set_num_threads(8)
    model = nn.Sequential(nn.Linear(88, 64), nn.ReLU(), nn.Dropout(0.5), nn.Linear(64, 4))
    opt = torch.optim.Adam(model.parameters(), lr=0.001, weight_decay=1e-4)
    generator = torch.Generator().manual_seed(0)
    for _ in range(25):
        for idx in torch.randperm(len(y), generator=generator).split(64):
            opt.zero_grad()
            nn.functional.cross_entropy(model(data[idx]), y[idx]).backward()
            opt.step()
    w1, b1, w2, b2 = [p.detach().numpy() for p in model.parameters()]
    bundle = dict(columns=columns, mean=mean, std=std, w1=w1, b1=b1, w2=w2, b2=b2)
    for split, folder in [("val", "voice"), ("test", "test_final")]:
        file = results / folder / f"{split}_EGEMAPS-ONLY.jsonl"
        expected = {r["id"]: r["level"] for r in map(json.loads, file.read_text().splitlines())}
        levels = audio_levels(bundle, np.stack([features[k] for k in expected]))
        if expected.keys() != load_labels(split).keys() or levels.tolist() != list(expected.values()):
            raise RuntimeError(f"{split} predictions differ; export aborted")
        print(split, len(levels), "levels matched")
    dest.mkdir(parents=True, exist_ok=False)
    np.savez(dest / "voice.npz", **bundle)
    rubric = json.loads((root / "ScriptGPT5.4/rubric.json").read_text(encoding="utf-8"))
    prefix = prompt_text(rubric, "PLACEHOLDER").removesuffix("PLACEHOLDER")
    (dest / "prompt.txt").write_text(prefix, encoding="utf-8")
    adapter = root / "kaggle/conf-sft/out-e2-v2/e2/epoch3"
    for name in ("adapter_config.json", "adapter_model.safetensors"):
        shutil.copyfile(adapter / name, dest / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workspace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.workspace.resolve(), args.output.resolve())
