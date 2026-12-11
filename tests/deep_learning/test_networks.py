"""Shape, gradient, preprocessing and secure checkpoint coverage."""

from datetime import date, timedelta
from importlib.metadata import version
from uuid import uuid4

import numpy as np
import pandas as pd
import pytest
import torch

from inventra_ai.deep_learning.models.networks import FAMILIES, Network, NetworkSpec
from inventra_ai.deep_learning.preprocessing.tensors import fit_tabular, tabular
from inventra_ai.deep_learning.sequences.windows import serving_window, windows
from inventra_ai.ml.contracts.datasets import CONTRACTS
from inventra_ai.ml.datasets.load import Unavailable
from inventra_ai.ml.registry.artifacts import load, publish


def spec(architecture):
    return NetworkSpec(
        architecture=architecture,
        inputs=1 if FAMILIES[architecture] == "demand" else 9,
        hidden=8,
        layers=1,
        dropout=0.1,
        length=7,
        kernel=3,
        latent=4,
    )


@pytest.mark.parametrize("architecture", FAMILIES)
def test_network_shapes_and_backpropagation(architecture):
    torch.set_num_threads(1)
    network = Network(spec(architecture))
    values = torch.ones(4, 7, 1) if network.sequence else torch.ones(4, 9)
    before = network.head[-1].bias.detach().clone()
    optimizer = torch.optim.Adam(network.parameters(), lr=0.01)
    output = network(values)
    assert output.shape == ((4, 9) if architecture == "autoencoder" else (4,))
    if network.sequence:
        assert (output > 0).all()
    output.sum().backward()
    assert all(p.grad.isfinite().all() for p in network.parameters())
    optimizer.step()
    assert not torch.equal(before, network.head[-1].bias)
    with pytest.raises(ValueError, match="dimensions"):
        network(torch.ones(4, 10))


def test_sequence_order_scope_zero_and_unknown_history():
    day = date(2025, 1, 1)
    frame = pd.DataFrame(
        {
            "date": [day + timedelta(days=i) for i in range(9)] * 2,
            "product_id": ["a"] * 9 + ["b"] * 9,
            "warehouse_id": "w",
            "unit_of_measure": "each",
            "confirmed_demand_quantity": list(range(9)) * 2,
            "demand_observed": [True] * 9 + [True, False] + [True] * 7,
        }
    )
    history = windows(frame, 7)
    assert set(history) == {7, 8}
    assert history[7].tolist() == list(range(7))
    assert serving_window(frame, frame.iloc[7], 7).tolist() == history[7].tolist()
    with pytest.raises(Unavailable, match="contiguous"):
        serving_window(frame, frame.iloc[16], 7)


def test_numeric_state_is_train_only_and_missing_mask_is_explicit():
    contract = CONTRACTS["supplier-delay"]
    rows = pd.DataFrame({col: [1, 3, np.nan, 999] for col in contract.numeric})
    rows["unit_of_measure"] = ["each", "each", "case", "each"]
    state = fit_tabular(rows.iloc[:2], contract)
    assert state["means"][contract.numeric[0]] == 2
    result = tabular(rows.iloc[2:], contract, state)
    assert result.dtype == np.float32
    assert result[0, :2].tolist() == [0, 1]
    assert result[0, -1] == 0


def test_state_dictionary_round_trip_and_tamper(tmp_path):
    network = Network(spec("gru")).eval()
    model_id = uuid4()
    metadata = {
        "framework": "pytorch",
        "family": "demand",
        "network": network.spec.model_dump(mode="json"),
        "dependencies": {"torch": version("torch")},
        "preprocessing": {"mean": 0.0, "scale": 1.0},
    }
    digest = publish(tmp_path, model_id, network, metadata)
    record = {"id": model_id, "contract": metadata, "artifact_checksum": digest}
    restored = load(tmp_path, record)
    values = torch.ones(2, 7, 1)
    torch.testing.assert_close(network(values), restored.model(values))
    with pytest.raises(Unavailable, match="integrity"):
        load(tmp_path, record | {"id": "../missing"})
    artifact = tmp_path / str(model_id) / "weights.pt"
    artifact.write_bytes(b"untrusted")
    with pytest.raises(Unavailable, match="integrity"):
        load(tmp_path, record)
