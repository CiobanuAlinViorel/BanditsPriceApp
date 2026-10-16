import numpy as np

rng = np.random.default_rng(42)
prices = np.array([15, 20, 25])
true_probs = np.array([0.30, 0.26, 0.16])

# Thompson Sampling for revenue, 5000 visitors
wins = np.ones(3)
losses = np.ones(3)
shown = np.zeros(3, dtype=int)
revenue = 0.0

for _ in range(5000):
    sampled = rng.beta(wins, losses)
    arm = int(np.argmax(sampled * prices))
    bought = rng.random() < true_probs[arm]
    wins[arm] += bought
    losses[arm] += 1 - bought
    shown[arm] += 1
    revenue += prices[arm] * bought

print("Times each price was shown:", dict(zip(prices, shown)))
print("Total revenue:", revenue)