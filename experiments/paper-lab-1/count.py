"""Toy task: pull exactly N tissues. After each pull the picture is the same again. Only NumPy.

Three policies copy the same expert: current frame only, last 8 frames, a small GRU memory.
Run: python3 count.py            (3 seeds, writes results.json)
     python3 count.py check      (self test: expert solves all, gradient check of the GRU)
"""
import json, sys
import numpy as np

DOWN, GRAB, UP, RELEASE, STOP = range(5)
D, K, H, TMAX = 3, 8, 48, 110


class Env:
    def __init__(self, n, rng):
        self.n, self.rng = n, rng
        self.h, self.hold, self.left, self.count, self.done = 1.0, 0, 0, 0, False

    def obs(self):
        o = np.zeros(D, np.float32)
        o[0] = self.h + self.rng.normal(0, 0.02)
        o[1] = self.hold
        o[2] = self.n / 10          # the asked count as one number, so 6, 7, 8 are not new switches
        return o

    def expert(self):
        if self.h == 0.5:
            return UP if self.hold else DOWN
        if self.h == 1.0:
            return RELEASE if self.hold else (STOP if self.count >= self.n else DOWN)
        return UP if self.hold else GRAB

    def step(self, a):
        if a == STOP and self.h == 1.0 and not self.hold:
            self.done = True
        elif self.h == 1.0 and self.hold and a == RELEASE:
            self.hold, self.count = 0, self.count + 1
        elif self.h == 1.0 and not self.hold and a == DOWN:
            self.h, self.left = 0.5, int(self.rng.integers(1, 3))   # the arm takes 1 or 2 frames
        elif self.h == 0.0 and not self.hold and a == GRAB:
            self.hold = 1
        elif self.h == 0.0 and self.hold and a == UP:
            self.h, self.left = 0.5, int(self.rng.integers(1, 3))
        elif self.h == 0.5 and a == (UP if self.hold else DOWN):
            self.left -= 1
            if self.left == 0:
                self.h = 1.0 if self.hold else 0.0

    def success(self):
        return self.done and self.count == self.n


def demos(rng, episodes):
    X = np.zeros((episodes, TMAX, D), np.float32)
    Y = np.zeros((episodes, TMAX), np.int64)
    M = np.zeros((episodes, TMAX), np.float32)
    for i in range(episodes):
        env = Env(int(rng.integers(1, 6)), rng)                    # training: N = 1..5
        for t in range(TMAX):
            X[i, t], Y[i, t], M[i, t] = env.obs(), env.expert(), 1
            env.step(Y[i, t])
            if env.done:
                break
        assert env.success()
    return X, Y, M


def stack(X, k):
    """Each frame with the k-1 frames before it (zeros before the start)."""
    out = [np.concatenate([np.zeros_like(X[:, :j]), X[:, :X.shape[1] - j]], 1) for j in range(k)]
    return np.concatenate(out, 2)


def softmax(z):
    z = z - z.max(-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(-1, keepdims=True)


def sig(z):
    return 1 / (1 + np.exp(-z))


class Adam:
    def __init__(self, p, lr):
        self.p, self.lr, self.t = p, lr, 0
        self.m = {k: np.zeros_like(v) for k, v in p.items()}
        self.v = {k: np.zeros_like(v) for k, v in p.items()}

    def step(self, g):
        self.t += 1
        norm = np.sqrt(sum(float((x * x).sum()) for x in g.values()))
        scale = min(1.0, 1.0 / (norm + 1e-9))
        for k in self.p:
            x = g[k] * scale
            self.m[k] = 0.9 * self.m[k] + 0.1 * x
            self.v[k] = 0.999 * self.v[k] + 0.001 * x * x
            self.p[k] -= self.lr * (self.m[k] / (1 - 0.9 ** self.t)) / (np.sqrt(self.v[k] / (1 - 0.999 ** self.t)) + 1e-8)


def init_mlp(rng, d):
    w = lambda a, b: (rng.normal(0, 1 / np.sqrt(a), (a, b))).astype(np.float32)
    return {"a": w(d, 64), "ab": np.zeros(64, np.float32), "b": w(64, 64), "bb": np.zeros(64, np.float32),
            "o": w(64, 5), "ob": np.zeros(5, np.float32)}


def mlp_logits(p, x):
    h1 = np.tanh(x @ p["a"] + p["ab"])
    h2 = np.tanh(h1 @ p["b"] + p["bb"])
    return h2 @ p["o"] + p["ob"], (h1, h2)


def mlp_grad(p, x, y):
    z, (h1, h2) = mlp_logits(p, x)
    d = softmax(z)
    d[np.arange(len(y)), y] -= 1
    d /= len(y)
    g = {"o": h2.T @ d, "ob": d.sum(0)}
    d2 = (d @ p["o"].T) * (1 - h2 * h2)
    g["b"], g["bb"] = h1.T @ d2, d2.sum(0)
    d1 = (d2 @ p["b"].T) * (1 - h1 * h1)
    g["a"], g["ab"] = x.T @ d1, d1.sum(0)
    return g


def init_gru(rng):
    w = lambda a, b: (rng.normal(0, 1 / np.sqrt(a), (a, b))).astype(np.float32)
    p = {"zr": w(D + H, 2 * H), "zrb": np.zeros(2 * H, np.float32), "c": w(D + H, H), "cb": np.zeros(H, np.float32),
         "o": w(H, 5), "ob": np.zeros(5, np.float32)}
    p["zrb"][:H] = -2.0     # start by keeping the memory
    return p


def gru_step(p, x, h):
    xh = np.concatenate([x, h], 1)
    zr = sig(xh @ p["zr"] + p["zrb"])
    z, r = zr[:, :H], zr[:, H:]
    xr = np.concatenate([x, r * h], 1)
    c = np.tanh(xr @ p["c"] + p["cb"])
    new = (1 - z) * h + z * c
    return new, (xh, z, r, xr, c, h)


def gru_grad(p, X, Y, M):
    B, T = Y.shape
    h = np.zeros((B, H), np.float32)
    cache, outs = [], []
    for t in range(T):
        h, k = gru_step(p, X[:, t], h)
        cache.append(k)
        outs.append(h)
    g = {k: np.zeros_like(v) for k, v in p.items()}
    total = M.sum()
    dh = np.zeros((B, H), np.float32)
    loss = 0.0
    for t in range(T - 1, -1, -1):
        prob = softmax(outs[t] @ p["o"] + p["ob"])
        loss -= float((np.log(prob[np.arange(B), Y[:, t]] + 1e-9) * M[:, t]).sum())
        d = prob.copy()
        d[np.arange(B), Y[:, t]] -= 1
        d *= (M[:, t] / total)[:, None]
        g["o"] += outs[t].T @ d
        g["ob"] += d.sum(0)
        dh = dh + d @ p["o"].T
        xh, z, r, xr, c, prev = cache[t]
        dc = dh * z * (1 - c * c)
        g["c"] += xr.T @ dc
        g["cb"] += dc.sum(0)
        dxr = dc @ p["c"].T
        drh = dxr[:, D:]
        dz = dh * (c - prev) * z * (1 - z)
        dr = drh * prev * r * (1 - r)
        dzr = np.concatenate([dz, dr], 1)
        g["zr"] += xh.T @ dzr
        g["zrb"] += dzr.sum(0)
        dh = dh * (1 - z) + drh * r + (dzr @ p["zr"].T)[:, D:]
    return g, loss / total


def train(kind, seed, iters):
    rng = np.random.default_rng(seed)
    X, Y, M = demos(rng, 1000)                                      # the same demonstrations for all three
    prng = np.random.default_rng(seed + 100)
    if kind == "gru":
        p = init_gru(prng)
        opt = Adam(p, 0.01)
        for it in range(iters["gru"]):
            i = prng.integers(0, len(X), 64)
            T = int(M[i].sum(1).max())
            g, loss = gru_grad(p, X[i, :T], Y[i, :T], M[i, :T])
            opt.step(g)
            if it % 500 == 0:
                print(" ", kind, seed, it, round(loss, 4), flush=True)
        return p
    k = K if kind == "stack" else 1
    Xs = stack(X, k)[M > 0]
    ys = Y[M > 0]
    p = init_mlp(prng, D * k)
    opt = Adam(p, 0.005)
    for _ in range(iters["mlp"]):
        i = prng.integers(0, len(ys), 512)
        opt.step(mlp_grad(p, Xs[i], ys[i]))
    return p


def evaluate(kind, p, n, episodes, seed, sample=False):
    rng = np.random.default_rng(seed)
    wins, ends = 0, {"stopped_early": 0, "took_too_many": 0, "no_stop_in_time": 0}
    for _ in range(episodes):
        env = Env(n, rng)
        h = np.zeros((1, H), np.float32)
        past = [np.zeros(D, np.float32)] * K
        for _t in range(TMAX):
            o = env.obs()
            if kind == "gru":
                h, _ = gru_step(p, o[None], h)
                z = h @ p["o"] + p["ob"]
            else:
                past = [o] + past[:-1]
                x = np.concatenate(past) if kind == "stack" else o
                z, _ = mlp_logits(p, x[None])
            a = int(rng.choice(5, p=softmax(z[0].astype(np.float64)))) if sample else int(z[0].argmax())
            env.step(a)
            if env.done or env.count > n:
                break
        if env.success():
            wins += 1
        elif env.count > n:
            ends["took_too_many"] += 1
        elif env.done:
            ends["stopped_early"] += 1
        else:
            ends["no_stop_in_time"] += 1
    return wins, ends


def wilson(k, n, z=1.96):
    p = k / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(float(max(0, mid - half)), 3), round(float(min(1, mid + half)), 3)]


def check():
    rng = np.random.default_rng(0)
    demos(rng, 200)                                                 # asserts that the expert always succeeds
    p = {k: v.astype(np.float64) for k, v in init_gru(rng).items()}
    X = rng.normal(0, 1, (3, 5, D))
    Y = rng.integers(0, 5, (3, 5))
    M = np.ones((3, 5))
    g, _ = gru_grad(p, X, Y, M)
    worst = 0.0
    for k in p:
        for _ in range(4):
            i = tuple(int(rng.integers(0, s)) for s in p[k].shape)
            old = p[k][i]
            p[k][i] = old + 1e-5
            up = gru_grad(p, X, Y, M)[1]
            p[k][i] = old - 1e-5
            down = gru_grad(p, X, Y, M)[1]
            p[k][i] = old
            num = (up - down) / 2e-5
            worst = max(worst, abs(num - g[k][i]) / max(1e-6, abs(num) + abs(g[k][i])))
    print("expert ok; worst relative gradient error", worst)
    assert worst < 1e-3


def main(iters={"mlp": 3000, "gru": 3000}, episodes=200):
    res, ends = {}, {}
    for seed in (0, 1, 2):
        for kind in ("frame", "stack", "gru"):
            p = train(kind, seed, iters)
            for n in range(1, 9):
                names = [(kind, 1000 + n, False)] + ([("frame_sampled", 2000 + n, True)] if kind == "frame" else [])
                for name, s, sample in names:
                    w, e = evaluate(kind, p, n, episodes, s, sample=sample)
                    res.setdefault(name, {}).setdefault(n, []).append(w)
                    for key, value in e.items():
                        ends.setdefault(name, {}).setdefault(n, {}).setdefault(key, 0)
                        ends[name][n][key] += value
            print(kind, seed, {n: v[-1] for n, v in res[kind].items()}, flush=True)
    table = {kind: {n: {"wins": v, "of": episodes * len(v), "rate": round(sum(v) / (episodes * len(v)), 3),
                        "wilson95_pooled": wilson(sum(v), episodes * len(v)), "failures": ends[kind][n]} for n, v in rows.items()}
             for kind, rows in res.items()}
    with open("results.json", "w") as f:
        json.dump({"train_n": [1, 5], "test_episodes_per_seed": episodes, "seeds": 3, "stack_frames": K,
                   "numpy": np.__version__, "python": sys.version.split()[0], "results": table}, f, indent=1)
    for kind, rows in table.items():
        print(kind, " ".join(f"{n}:{r['rate']:.2f}" for n, r in rows.items()))


if __name__ == "__main__":
    check() if sys.argv[1:] == ["check"] else main()
