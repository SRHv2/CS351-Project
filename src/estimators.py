"""Small CPU estimators. Store coefficients as JSON so serving needs only NumPy."""

import numpy as np

SEED = 351


def scaler(x):
    try:
        from sklearn.preprocessing import StandardScaler
    except ImportError:
        mean, sd = x.mean(0), x.std(0)
    else:
        fitted = StandardScaler().fit(x)
        mean, sd = fitted.mean_, fitted.scale_
    return {"mean": mean.tolist(), "scale": np.where(sd < 1e-10, 1, sd).tolist()}


def transform(x, fitted):
    return (x - np.asarray(fitted["mean"])) / np.asarray(fitted["scale"])


def ridge(x, y, alpha):
    scale = scaler(x)
    z = transform(x, scale)
    bias = y.mean(0)
    w = np.linalg.solve(z.T @ z + alpha * np.eye(z.shape[1]), z.T @ (y - bias))
    return dict(kind="ridge", scale=scale, weight=w.tolist(), intercept=bias.tolist(), alpha=alpha)


def softmax(scores):
    ex = np.exp(scores - scores.max(1, keepdims=True))
    return ex / ex.sum(1, keepdims=True)


def logistic(x, y, penalty, steps=320):
    scale = scaler(x)
    z = transform(x, scale)
    target = np.eye(3)[y]
    w = np.zeros((z.shape[1], 3))
    bias = np.zeros(3)
    for _ in range(steps):
        error = softmax(z @ w + bias) - target
        w -= 0.24 * (z.T @ error / len(z) + penalty * w)
        bias -= 0.24 * error.mean(0)
    return dict(
        kind="logistic", scale=scale, weight=w.tolist(), intercept=bias.tolist(), penalty=penalty, iterations=steps
    )


def forest(x, y, task, depth, trees=15):
    """Bootstrap CART forest. Try 8 quantile thresholds on a random feature subset at each split."""
    rng = np.random.default_rng(SEED)
    response = np.eye(3)[y] if task == "classification" else y.reshape(-1, 1)

    def build(rows, level):
        yy = response[rows]
        total = yy.sum(0)
        node = {"value": (total / len(rows)).tolist()}
        if level >= depth or len(rows) < 40 or (yy == yy[0]).all():
            return node
        best_gain = 1e-9
        best = None
        for j in rng.choice(x.shape[1], size=8, replace=False):
            xx = x[rows, j]
            thresholds = np.unique(np.quantile(xx, np.arange(1, 9) / 9))
            for t in thresholds:
                left = xx <= t
                n, m = int(left.sum()), int((~left).sum())
                if min(n, m) < 16:
                    continue
                a = yy[left].sum(0)
                b = total - a
                # Squared-error reduction; one-hot squared error is Gini impurity.
                gain = a @ a / n + b @ b / m - total @ total / len(rows)
                if gain > best_gain:
                    best_gain, best = gain, (int(j), float(t), left)
        if best:
            j, t, left = best
            node.update(
                feature=j, threshold=t, left=build(rows[left], level + 1), right=build(rows[~left], level + 1)
            )
        return node

    roots = [build(rng.integers(len(x), size=min(len(x), 3500)), 0) for _ in range(trees)]
    return dict(kind="forest", task=task, depth=depth, trees=roots, seed=SEED)


def raw_predict(model, x):
    kind = model["kind"]
    if kind in {"ridge", "logistic"}:
        score = transform(x, model["scale"]) @ np.asarray(model["weight"]) + model["intercept"]
        return softmax(score) if kind == "logistic" else score
    if kind == "dummy":
        return np.tile(np.eye(3)[model["class"]], (len(x), 1))
    if kind == "last_category":
        return np.eye(3)[np.digitize(x[:, 0], model["thresholds"])]
    if kind == "persistence":
        return x[:, :1]
    width = len(model["trees"][0]["value"])
    out = np.zeros((len(x), width))

    def visit(node, rows):
        if not len(rows):
            return
        if "feature" not in node:
            out[rows] += node["value"]
        else:
            left = x[rows, node["feature"]] <= node["threshold"]
            visit(node["left"], rows[left])
            visit(node["right"], rows[~left])

    for tree in model["trees"]:
        visit(tree, np.arange(len(x)))
    return out / len(model["trees"])


def predict(model, x):
    return np.maximum(0.0, raw_predict(model, x))


def descent_example(x, y, steps=120):
    z = transform(x, scaler(x))[:, :3]
    w = np.zeros(3)
    bias = y.mean()
    costs = []
    for _ in range(steps):
        residual = z @ w + bias - y
        costs.append(float(np.mean(residual**2) / 2))
        w -= 0.08 * z.T @ residual / len(y)
        bias -= 0.08 * residual.mean()
    return costs
