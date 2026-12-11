"""Optuna configuration search inside purged expanding folds."""

from time import monotonic

from inventra_ai.ml.datasets.load import Unavailable
from inventra_ai.ml.splitting.temporal import expanding_folds


def tune(config, architecture, dataset, train, deadline, fit_trial):
    if not config.trials:
        return config, []
    import optuna

    folds = list(expanding_folds(train, dataset.contract, 3, config.min_samples))
    if len(folds) < 2:
        return config, []

    def objective(trial):
        fields = {
            "learning_rate": trial.suggest_float(
                "learning_rate", 0.0003, 0.004, log=True
            ),
            "hidden_size": trial.suggest_categorical("hidden_size", [16, 32, 64]),
            "layers": trial.suggest_int("layers", 1, 2),
            "dropout": trial.suggest_float("dropout", 0, 0.35),
            "batch_size": trial.suggest_categorical("batch_size", [32, 64]),
            "weight_decay": trial.suggest_float("weight_decay", 1e-6, 0.01, log=True),
        }
        if architecture in {"lstm", "gru", "cnn"}:
            fields["sequence_length"] = trial.suggest_categorical(
                "sequence_length",
                sorted({7, min(14, config.sequence_length), config.sequence_length}),
            )
        if architecture == "cnn":
            fields["kernel_size"] = trial.suggest_categorical("kernel_size", [3, 5, 7])
        if architecture == "autoencoder":
            fields["latent_size"] = trial.suggest_categorical("latent_size", [4, 8, 16])
        selected = config.model_copy(update=fields | {"epochs": min(config.epochs, 8)})
        scores = []
        for step, (prior, future) in enumerate(folds):
            if monotonic() >= deadline:
                raise optuna.TrialPruned()
            try:
                fit = fit_trial(selected, train.iloc[prior], train.iloc[future])
            except Unavailable as error:
                trial.set_user_attr("reason", str(error))
                raise optuna.TrialPruned() from None
            best = fit[2]["best_epoch"] - 1
            scores.append(fit[2]["epochs"][best]["validation_objective"])
            trial.report(sum(scores) / len(scores), step)
            if trial.should_prune():
                raise optuna.TrialPruned()
        return sum(scores) / len(scores)

    study = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=config.seed))
    study.optimize(
        objective, n_trials=config.trials, timeout=max(0, deadline - monotonic())
    )
    records = [
        {
            "number": trial.number,
            "state": trial.state.name,
            "value": trial.value,
            "parameters": trial.params,
            "details": trial.user_attrs,
        }
        for trial in study.trials
    ]
    if any(item["state"] == "COMPLETE" for item in records):
        return config.model_copy(update=study.best_params), records
    return config, records
