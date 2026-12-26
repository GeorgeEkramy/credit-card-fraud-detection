"""PyTorch models: a supervised MLP and an unsupervised autoencoder.

Standardisation lives inside the network, so the exported ONNX file takes the
same raw features as every other model.
"""

import numpy as np
import torch
from torch import nn


class _Standardise(nn.Module):
    def __init__(self, features: np.ndarray):
        super().__init__()
        self.register_buffer("mean", torch.tensor(features.mean(axis=0), dtype=torch.float32))
        self.register_buffer("scale", torch.tensor(features.std(axis=0) + 1e-6, dtype=torch.float32))

    def forward(self, x):
        return ((x - self.mean) / self.scale).clamp(-10, 10)


def _block(inputs: int, outputs: int, dropout: float) -> list[nn.Module]:
    return [nn.Linear(inputs, outputs), nn.BatchNorm1d(outputs), nn.SiLU(), nn.Dropout(dropout)]


def build_mlp(features: np.ndarray, width: int, dropout: float) -> nn.Module:
    return nn.Sequential(
        _Standardise(features),
        *_block(features.shape[1], width, dropout),
        *_block(width, width // 2, dropout),
        *_block(width // 2, width // 4, dropout),
        nn.Linear(width // 4, 1),
    )


def fit_network(
    network: nn.Module,
    features: np.ndarray,
    targets: torch.Tensor,
    loss_fn,
    *,
    epochs: int,
    learning_rate: float,
    weight_decay: float,
    batch_size: int = 2048,
) -> nn.Module:
    inputs = torch.tensor(features, dtype=torch.float32)
    optimiser = torch.optim.AdamW(network.parameters(), lr=learning_rate, weight_decay=weight_decay)
    steps = epochs * (len(inputs) // batch_size)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimiser, max_lr=learning_rate, total_steps=max(steps, 1))
    network.train()
    for _ in range(epochs):
        order = torch.randperm(len(inputs))
        for start in range(0, len(order) - batch_size + 1, batch_size):
            batch = order[start : start + batch_size]
            optimiser.zero_grad()
            loss_fn(network(inputs[batch]), targets[batch]).backward()
            optimiser.step()
            schedule.step()
    return network.eval()


def export_onnx(network: nn.Module, width: int, path) -> None:
    torch.onnx.export(
        network.eval(),
        (torch.zeros(2, width),),
        str(path),
        input_names=["features"],
        output_names=["logit"],
        dynamic_shapes=({0: torch.export.Dim("batch", min=1)},),
        external_data=False,
        verbose=False,
    )
