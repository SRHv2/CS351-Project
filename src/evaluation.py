import numpy as np


def reg_scores(y, pred):
    y, pred = np.asarray(y).ravel(), np.asarray(pred).ravel()
    r = pred - y
    sst = ((y - y.mean()) ** 2).sum()
    return dict(
        mae=float(np.abs(r).mean()),
        rmse=float(np.sqrt((r * r).mean())),
        r2=float(1 - r @ r / sst) if sst > 0 else None,
    )


def class_scores(y, pred):
    c = np.zeros((3, 3), int)
    np.add.at(c, (y, pred), 1)
    tp = np.diag(c)
    precision = tp / np.maximum(1, c.sum(0))
    recall = tp / np.maximum(1, c.sum(1))
    f1 = 2 * precision * recall / np.maximum(1e-15, precision + recall)
    return dict(
        accuracy=float(tp.sum() / c.sum()),
        precision=float(precision.mean()),
        recall=float(recall.mean()),
        macro_f1=float(f1.mean()),
        confusion=c.tolist(),
        per_class={
            k: dict(
                precision=float(precision[i]), recall=float(recall[i]), f1=float(f1[i]), support=int(c[i].sum())
            )
            for i, k in enumerate(("low", "medium", "high"))
        },
    )


def drift(train, recent, names):
    """PSI with frozen train deciles, edge overflow bins, and a 0.5-count correction."""
    rows = []
    for j, name in enumerate(names):
        a, b = train[:, j], recent[:, j]
        a, b = a[np.isfinite(a)], b[np.isfinite(b)]
        if not len(a) or not len(b):
            rows.append(dict(feature=name, psi=None, alert=None))
            continue
        cuts = np.unique(np.quantile(a, np.arange(1, 10) / 10))
        bins = np.r_[-np.inf, cuts, np.inf]
        p = np.histogram(a, bins)[0] + 0.5
        q = np.histogram(b, bins)[0] + 0.5
        p, q = p / p.sum(), q / q.sum()
        psi = float(np.sum((q - p) * np.log(q / p)))
        rows.append(
            dict(
                feature=name,
                psi=psi,
                alert=psi >= 0.25,
                reference_mean=float(a.mean()),
                recent_mean=float(b.mean()),
            )
        )
    return rows
