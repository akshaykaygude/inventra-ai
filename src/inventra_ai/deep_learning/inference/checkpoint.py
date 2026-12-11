"""CPU checkpoint reconstruction and shared scoring adapters."""

import io
from importlib.metadata import version
from pickle import UnpicklingError

import numpy as np
import torch

from inventra_ai.deep_learning.models.networks import FAMILIES, Network, NetworkSpec
from inventra_ai.deep_learning.preprocessing.tensors import sequences, tabular
from inventra_ai.deep_learning.sequences.windows import serving_window, windows
from inventra_ai.deep_learning.training.engine import output
from inventra_ai.ml.datasets.load import Unavailable


def write(path, model, metadata):
    torch.save(
        {
            "state_dict": {
                key: tensor.detach().cpu() for key, tensor in model.state_dict().items()
            },
            "metadata": metadata,
        },
        path,
    )


def restore(blob, metadata):
    try:
        for package, expected in metadata["dependencies"].items():
            if (
                package not in {"torch", "numpy", "pandas"}
                or version(package) != expected
            ):
                raise ValueError("Checkpoint dependency mismatch")
        spec = NetworkSpec.model_validate(metadata["network"])
        if FAMILIES[spec.architecture] != metadata["family"]:
            raise ValueError("Checkpoint family mismatch")
        packed = torch.load(io.BytesIO(blob), map_location="cpu", weights_only=True)
        if packed["metadata"] != metadata:
            raise ValueError("Checkpoint metadata mismatch")
        torch.set_num_threads(1)
        model = Network(spec)
        model.load_state_dict(packed["state_dict"], strict=True)
    except (KeyError, TypeError, ValueError, RuntimeError, EOFError, UnpicklingError):
        raise Unavailable("Registered checkpoint cannot be reconstructed") from None
    return NeuralPipeline(model.eval(), metadata["preprocessing"])


class NeuralPipeline:
    def __init__(self, model, preprocessing):
        self.model = model
        self.preprocessing = preprocessing

    def prepare(self, contract, rows, *, frame=None, history=None):
        if not self.model.sequence:
            return tabular(rows, contract, self.preprocessing)
        length = self.model.spec.length
        if history is None:
            if frame is None:
                raise Unavailable("Approved historical sequence is required")
            values = [serving_window(frame, row, length) for _, row in rows.iterrows()]
        else:
            values = [history[index][-length:] for index in rows.index]
        return sequences(np.stack(values), self.preprocessing)

    def predict(self, contract, rows, *, frame=None, history=None):
        return output(
            self.model, self.prepare(contract, rows, frame=frame, history=history)
        )

    def eligible_history(self, rows, frame):
        if not self.model.sequence:
            return rows
        history = windows(frame, self.model.spec.length)
        return rows.loc[rows.index.isin(history)]
