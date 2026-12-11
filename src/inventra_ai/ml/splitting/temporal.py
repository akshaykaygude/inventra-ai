"""Global expanding windows with outcome-time purging."""

import numpy as np
import pandas as pd


def expanding_folds(frame, contract, folds, min_train_rows):
    dates = pd.to_datetime(frame[contract.day])
    blocks = np.array_split(np.sort(dates.unique()), folds + 1)
    ends = pd.to_datetime(frame[contract.target_end]) if contract.target_end else dates
    for block in blocks[1:]:
        if not len(block):
            continue
        train = np.flatnonzero((dates < block[0]) & (ends < block[0]))
        validation = np.flatnonzero(dates.isin(block))
        if len(train) >= min_train_rows and len(validation):
            yield train, validation
