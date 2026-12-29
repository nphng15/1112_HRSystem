"""FSE-GNN-PJF adapter for resume--job fit ranking.

The model architecture and graph construction deliberately mirror
``fsegnn_pjf.ipynb`` used to train the supplied checkpoint.  The checkpoint
contains its vocabulary, Word2Vec embedding matrix, and PMI graph statistics.
"""
from __future__ import annotations

import math
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from backend.app.rag.model_lock import exclusive_load
from backend.app.rag.neural_ranker import cv_chunks, jd_chunks

PAD, UNK = 0, 1
CONFIG = {"embedding_dim": 128, "cooc_window": 2, "gat_hidden": 128,
          "gat_heads": 8, "diff_layers": 2, "diff_heads": 8,
          "diff_ffn": 2048, "lambda_init": .8, "kan_grid_size": 5,
          "kan_degree": 3, "n_classes": 2, "dropout": .25}


def tokenize(text: str, max_tokens: int = 384) -> List[str]:
    """Tokenize exactly as the FSEGNN-PJF training notebook did."""
    return re.findall(r"[a-z]+(?:'[a-z]+)?|\d+", str(text).lower())[:max_tokens]


def _torch():
    try:
        import torch
        import torch.nn as nn
        import torch.nn.functional as F
        return torch, nn, F
    except ImportError as exc:
        raise RuntimeError("FSEGNN-PJF requires PyTorch; install requirements.txt") from exc


def _model_class():
    torch, nn, F = _torch()

    class DiffAttention(nn.Module):
        def __init__(self, dim=128, heads=8, lambda_init=.8):
            super().__init__(); assert dim % heads == 0
            self.dim, self.heads, self.d = dim, heads, dim // heads
            self.q1 = nn.Linear(dim, dim, bias=False); self.q2 = nn.Linear(dim, dim, bias=False)
            self.k1 = nn.Linear(dim, dim, bias=False); self.k2 = nn.Linear(dim, dim, bias=False)
            self.v = nn.Linear(dim, dim, bias=False); self.out = nn.Linear(dim, dim, bias=False)
            self.lam = nn.Parameter(torch.tensor(float(lambda_init)))
            self.scale = nn.Parameter(torch.ones(dim)); self.lambda_init = float(lambda_init)
        def split(self, x): return x.view(x.size(0), x.size(1), self.heads, self.d).transpose(1, 2)
        def forward(self, x, mask):
            q1, q2, k1, k2, v = map(self.split, (self.q1(x), self.q2(x), self.k1(x), self.k2(x), self.v(x)))
            a1 = (q1 @ k1.transpose(-1, -2)) / math.sqrt(self.d)
            a2 = (q2 @ k2.transpose(-1, -2)) / math.sqrt(self.d)
            a1 = a1.masked_fill(~mask[:, None, None, :].bool(), torch.finfo(a1.dtype).min)
            a2 = a2.masked_fill(~mask[:, None, None, :].bool(), torch.finfo(a2.dtype).min)
            z = (torch.softmax(a1, -1) - self.lam * torch.softmax(a2, -1)) @ v
            z = z.transpose(1, 2).contiguous().view(x.size(0), x.size(1), self.dim)
            z = z * torch.rsqrt(z.pow(2).mean(-1, keepdim=True) + 1e-6) * self.scale
            return self.out(z) * (1 - self.lambda_init)

    class DiffBlock(nn.Module):
        def __init__(self, dim=128, heads=8, ffn=2048, lambda_init=.8):
            super().__init__(); self.attn = DiffAttention(dim, heads, lambda_init)
            self.n1 = nn.LayerNorm(dim); self.n2 = nn.LayerNorm(dim); self.drop = nn.Dropout(CONFIG["dropout"])
            self.ff = nn.Sequential(nn.Linear(dim, ffn), nn.GELU(), nn.Linear(ffn, dim))
        def forward(self, x, mask):
            x = x + self.drop(self.attn(self.n1(x), mask)); x = x + self.drop(self.ff(self.n2(x)))
            return x * mask.unsqueeze(-1)

    class GATLayer(nn.Module):
        def __init__(self, dim=128, heads=8, concat=True):
            super().__init__(); self.heads, self.concat = heads, concat
            out = dim // heads if concat else dim
            self.proj = nn.ModuleList([nn.Linear(dim, out, bias=False) for _ in range(heads)])
            self.att = nn.ParameterList([nn.Parameter(torch.empty(2 * out)) for _ in range(heads)])
            for a in self.att: nn.init.xavier_uniform_(a.unsqueeze(0))
        def forward(self, x, adj, mask):
            edge = adj > 0; eye = torch.eye(x.size(1), device=x.device, dtype=torch.bool)[None]
            edge = (edge | eye) & mask[:, None, :].bool(); outs = []
            for proj, a in zip(self.proj, self.att):
                h = proj(x); left = (h * a[:h.size(-1)]).sum(-1); right = (h * a[h.size(-1):]).sum(-1)
                e = F.leaky_relu(left[:, :, None] + right[:, None, :], .2).masked_fill(~edge, torch.finfo(h.dtype).min)
                outs.append(F.dropout(torch.softmax(e, -1), p=CONFIG["dropout"], training=self.training) @ h)
            z = torch.cat(outs, -1) if self.concat else torch.stack(outs).mean(0)
            return F.leaky_relu(z, .2) * mask.unsqueeze(-1)

    class CubicKANLayer(nn.Module):
        def __init__(self, in_dim, out_dim, grid_size=5, lo=-3., hi=3.):
            super().__init__(); self.lo, self.hi, self.grid_size = lo, hi, grid_size
            self.base = nn.Parameter(torch.empty(out_dim, in_dim)); self.coef = nn.Parameter(torch.empty(out_dim, in_dim, grid_size))
            self.centers = nn.Parameter(torch.linspace(lo, hi, grid_size), requires_grad=False)
            nn.init.xavier_uniform_(self.base); nn.init.normal_(self.coef, std=.01)
        def forward(self, x):
            step = (self.hi - self.lo) / (self.grid_size - 1); a = ((x.unsqueeze(-1) - self.centers) / step).abs()
            basis = torch.where(a < 1, 2 / 3 - a.square() + .5 * a.pow(3), torch.where(a < 2, (2 - a).clamp_min(0).pow(3) / 6, torch.zeros_like(a)))
            return F.linear(F.silu(x), self.base) + torch.einsum("bid,oid->bo", basis, self.coef)

    class FSEGNNPJF(nn.Module):
        def __init__(self, vocab_size, embedding_matrix=None):
            super().__init__(); d = CONFIG["embedding_dim"]
            self.embedding = nn.Embedding(vocab_size, d, padding_idx=PAD); self.dropout = nn.Dropout(CONFIG["dropout"])
            if embedding_matrix is not None:
                with torch.no_grad(): self.embedding.weight.copy_(torch.as_tensor(embedding_matrix, dtype=torch.float32))
            self.diff = nn.ModuleList([DiffBlock(d, CONFIG["diff_heads"], CONFIG["diff_ffn"], CONFIG["lambda_init"]) for _ in range(CONFIG["diff_layers"])])
            self.skill_v = nn.Linear(d, 1, bias=False); self.skill_w = nn.Linear(d, d); self.skill_b = nn.Parameter(torch.zeros(d))
            self.gat1 = GATLayer(d, CONFIG["gat_heads"], concat=True); self.gat2 = GATLayer(d, CONFIG["gat_heads"], concat=False)
            fused = 2 * d; self.w_cos = nn.Parameter(torch.ones(1)); self.w_dot = nn.Parameter(torch.ones(1))
            self.bilinear = nn.Bilinear(fused, fused, 1, bias=False); self.kan = CubicKANLayer(3 + 3 * fused, CONFIG["n_classes"], CONFIG["kan_grid_size"])
        def encode_text(self, ids, mask, adj):
            x = self.dropout(self.embedding(ids)); z = x
            for layer in self.diff: z = layer(z, mask)
            score = self.skill_v(torch.tanh(self.skill_w(z) + self.skill_b)).squeeze(-1).masked_fill(~mask.bool(), -1e4)
            semantic = (torch.softmax(score, -1).unsqueeze(-1) * z).sum(1)
            g = self.gat1(x, adj, mask); g = self.gat2(g, adj, mask)
            graph = g.masked_fill(~mask.unsqueeze(-1).bool(), -1e4).max(1).values
            return semantic, graph
        def forward(self, r_ids, r_mask, r_adj, j_ids, j_mask, j_adj):
            sr, gr = self.encode_text(r_ids, r_mask, r_adj); sj, gj = self.encode_text(j_ids, j_mask, j_adj)
            vr, vj = torch.cat([sr, gr], -1), torch.cat([sj, gj], -1)
            m1 = torch.stack([F.cosine_similarity(vr, vj, dim=-1) * self.w_cos, (vr * vj).sum(-1) * self.w_dot], -1)
            return self.kan(self.dropout(torch.cat([m1, self.bilinear(vr, vj), torch.cat([vr, vj, (vr - vj).abs()], -1)], -1)))
    return FSEGNNPJF


class FSEGNNPJFRanker:
    """MiniLM Top-30 retrieval followed by FSE-GNN-PJF reranking."""
    MAX_SEQ = 512
    def __init__(self, model_path: Optional[str] = None, device: Optional[str] = None,
                 batch_size: int = 4, top_k_stage1: int = 30,
                 bi_model: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self.model_path = model_path or os.environ.get("FSEGNN_PJF_MODEL_PATH", "fsegnn_pjf/fsegnn_pjf.pt")
        self._device, self.batch_size, self.top_k_stage1 = device, batch_size, top_k_stage1
        self.bi_model, self._bi = bi_model, None
        self._model, self._vocab, self._pmis = None, None, None
        self._max_tokens, self._model_version = None, None
    @property
    def device(self):
        torch, _, _ = _torch()
        if self._device is None: self._device = "cuda" if torch.cuda.is_available() else "cpu"
        return self._device
    @exclusive_load
    def _load(self):
        if self._model is not None: return
        path = Path(self.model_path)
        if not path.is_file(): raise FileNotFoundError(f"FSEGNN-PJF checkpoint not found: {path}. Set FSEGNN_PJF_MODEL_PATH.")
        torch, _, _ = _torch(); ckpt = torch.load(path, map_location="cpu", weights_only=False)
        required = {"state_dict", "vocab", "pmis", "embedding", "metadata"}
        if not isinstance(ckpt, dict) or not required.issubset(ckpt): raise ValueError("Invalid FSEGNN-PJF checkpoint: expected state_dict, vocab, pmis, embedding, metadata. Retrain/export it with the current notebook.")
        metadata = ckpt["metadata"]
        metadata_required = {"model_version", "fold_id", "fold_scheme_total", "max_tokens",
                             "cooc_window", "graph_policy", "pmi_scope", "word2vec"}
        if not isinstance(metadata, dict) or not metadata_required.issubset(metadata):
            raise ValueError(f"Invalid FSEGNN-PJF checkpoint metadata: expected {sorted(metadata_required)}.")
        if not isinstance(metadata["max_tokens"], int) or metadata["max_tokens"] <= 0:
            raise ValueError("Invalid FSEGNN-PJF checkpoint metadata: max_tokens must be a positive integer.")
        if metadata["graph_policy"] != "all_positions_with_known_pmi":
            raise ValueError(f"Unsupported FSEGNN-PJF graph policy: {metadata['graph_policy']!r}.")
        model = _model_class()(len(ckpt["vocab"]), embedding_matrix=ckpt["embedding"]); model.load_state_dict(ckpt["state_dict"])
        self._model, self._vocab, self._pmis = model.to(self.device).eval(), ckpt["vocab"], ckpt["pmis"]
        self._max_tokens, self._model_version = metadata["max_tokens"], metadata["model_version"]
    @exclusive_load
    def _load_bi(self):
        if self._bi is None:
            from sentence_transformers import SentenceTransformer
            self._bi = SentenceTransformer(self.bi_model, device=self.device)
            self._bi.max_seq_length = self.MAX_SEQ
        return self._bi
    def _stage1(self, jd: str, chunks_per_cv: List[List[str]]) -> np.ndarray:
        """Same MiniLM chunk retrieval used by NeuralRanker._stage1."""
        model = self._load_bi()
        encode = lambda texts: model.encode(texts, normalize_embeddings=True, batch_size=128,
                                           convert_to_numpy=True, show_progress_bar=False)
        query = encode(jd_chunks(jd)).mean(axis=0)
        query /= np.linalg.norm(query)
        flat = [chunk for chunks in chunks_per_cv for chunk in chunks]
        similarities = encode(flat) @ query if flat else np.array([])
        scores, offset = np.full(len(chunks_per_cv), -np.inf), 0
        for index, chunks in enumerate(chunks_per_cv):
            if chunks:
                scores[index] = similarities[offset:offset + len(chunks)].max()
            offset += len(chunks)
        return scores
    def _ids(self, text: str) -> List[int]: return [self._vocab.get(t, UNK) for t in tokenize(text, self._max_tokens)] or [UNK]
    @staticmethod
    def _adj(ids: Sequence[int], pmi: Dict[Tuple[int, int], float]) -> np.ndarray:
        arr = np.zeros((len(ids), len(ids)), dtype=np.float32)
        for i, u in enumerate(ids):
            for j, v in enumerate(ids):
                if i != j: arr[i, j] = pmi.get((u, v), 0.)
        return arr
    def _predict(self, resumes: Sequence[str], jd: str) -> np.ndarray:
        self._load(); torch, _, _ = _torch(); scores = []; jids = self._ids(jd)
        with torch.no_grad():
            for start in range(0, len(resumes), self.batch_size):
                rbatch = [self._ids(text) for text in resumes[start:start + self.batch_size]]; b = len(rbatch); mr, mj = max(map(len, rbatch)), len(jids)
                ri = torch.full((b, mr), PAD, dtype=torch.long); rm = torch.zeros((b, mr)); ra = torch.zeros((b, mr, mr))
                ji = torch.full((b, mj), PAD, dtype=torch.long); jm = torch.ones((b, mj)); ja = torch.zeros((b, mj, mj))
                for i, ids in enumerate(rbatch): ri[i, :len(ids)] = torch.tensor(ids); rm[i, :len(ids)] = 1.; ra[i, :len(ids), :len(ids)] = torch.from_numpy(self._adj(ids, self._pmis[0])); ji[i, :len(jids)] = torch.tensor(jids); ja[i] = torch.from_numpy(self._adj(jids, self._pmis[1]))
                logits = self._model(ri.to(self.device), rm.to(self.device), ra.to(self.device), ji.to(self.device), jm.to(self.device), ja.to(self.device))
                scores.extend(torch.softmax(logits, -1)[:, 1].cpu().numpy().tolist())
        return np.asarray(scores)
    def rank_candidates(self, resumes_df: pd.DataFrame, job_description: str, job_skills: str = "", text_column: str = "Resume_str", id_column: str = "ID", category_column: str = "Category", top_k: int = 10) -> List[Dict[str, Any]]:
        if resumes_df.empty or not job_description: return []
        texts = resumes_df[text_column].fillna("").astype(str).tolist()
        chunks = [cv_chunks(text) for text in texts]
        if len(resumes_df) <= self.top_k_stage1:
            stage1, candidates = None, list(range(len(resumes_df)))
        else:
            stage1 = self._stage1(job_description, chunks)
            candidates = [int(i) for i in np.argsort(-stage1, kind="stable")[:self.top_k_stage1]]
        candidates = [index for index in candidates if chunks[index]]
        scores = self._predict([texts[index] for index in candidates], job_description) if candidates else []
        rows = []
        for index, score in zip(candidates, scores):
            row = resumes_df.iloc[index]
            rows.append({"resume_id": str(row[id_column]), "category": row.get(category_column),
                         "s_cv": float(score), "doc_sim": None if stage1 is None else float(stage1[index]),
                         "skill_coverage": None, "matched_skills": [], "model": "fsegnn-pjf",
                         "model_version": self._model_version, "stage": "fsegnn",
                         "n_chunks": len(chunks[index])})
        rows.sort(key=lambda item: item["s_cv"], reverse=True)
        for rank, row in enumerate(rows[:top_k], 1): row["rank"] = rank
        return rows[:top_k]
