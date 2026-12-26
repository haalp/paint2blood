"""Searches the same positions with sunfish.py and with the port, and compares every step of both.

A step is a depth, the score it was asked about, the score it found, the best move and how many positions were visited so far.
usage: compare.py ORIGINAL ENGINE GAMES DEPTH [SEED]"""
import os, random, subprocess, sys, time

sys.path.insert(0, sys.argv[1])
import sunfish

# For a port built with smaller tables, to see that both forget the same things.
sunfish.TABLE_SIZE = int(os.environ.get("TABLE_SIZE", sunfish.TABLE_SIZE))

def port(moves, depth):
    engine.stdin.write(f"position startpos moves {' '.join(moves)}\ngo depth {depth} trace 1\n")
    engine.stdin.flush()
    steps = []
    while True:
        words = engine.stdout.readline().split()
        if words[0] == "bestmove":
            return steps
        if words[:2] == ["info", "string"]:
            steps.append(tuple(words[2:]))


def shown(m, black):
    i, j = (119 - m.i, 119 - m.j) if black else (m.i, m.j)
    return sunfish.render(i) + sunfish.render(j) + m.prom.lower()


def replayed(moves):
    history = [sunfish.Position(sunfish.initial, 0, (True, True), (True, True), 0, 0)]
    for n, text in enumerate(moves):
        i, j = sunfish.parse(text[:2]), sunfish.parse(text[2:4])
        i, j = (119 - i, 119 - j) if n % 2 else (i, j)
        history.append(history[-1].move(sunfish.Move(i, j, text[4:].upper())))
    return history


def original(searcher, moves, depth):
    history, steps = replayed(moves), []
    searcher.soft = 1 << 63
    for d, gamma, score, m in searcher.search(history):
        if d == depth:
            searcher.soft = 0  # stop after this depth, before the next one leaves anything behind
        steps.append((str(d), str(gamma), str(score), shown(m, len(moves) % 2) if m else "-", str(searcher.nodes)))
    return steps


if __name__ == "__main__":
    engine = subprocess.Popen([sys.argv[2]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    games, depth, rng = int(sys.argv[3]), int(sys.argv[4]), random.Random(int(sys.argv[5]) if len(sys.argv) > 5 else 1)
    searches = steps = nodes = 0
    took = [0.0, 0.0]
    for game in range(games):
        # One searcher for a whole game, as in play: what it learned about good moves stays.
        engine.stdin.write("ucinewgame\n")
        sunfish.pst["K"] = sunfish.K_MID
        searcher, moves = sunfish.Searcher(), []
        for ply in range(rng.randrange(20, 160)):
            here = replayed(moves)[-1]
            legal = [m for m in here.gen_moves() if not here.move(m).king_capture()]
            if not legal:
                break
            best = None
            if ply % 5 == game % 5:
                a = time.perf_counter()
                want = original(searcher, moves, depth)
                b = time.perf_counter()
                got = port(moves, depth)
                c = time.perf_counter()
                if want != got:
                    first = next(n for n in range(max(len(want), len(got))) if want[n:n + 1] != got[n:n + 1])
                    sys.exit(f"DIFFERENT after {' '.join(moves)}\nstep {first}: original {want[first:first + 1]}, port {got[first:first + 1]}")
                searches, steps, nodes = searches + 1, steps + len(want), nodes + int(want[-1][-1])
                took[0] += b - a
                took[1] += c - b
                best = want[-1][3]
            moves.append(best if best and best != "-" and rng.random() < 0.7 else shown(rng.choice(legal), len(moves) % 2))
    print(f"{searches} searches in {games} games, {steps:,} steps and {nodes:,} positions: 0 different")
    print(f"original {nodes / took[0]:,.0f} positions/s, port {nodes / took[1]:,.0f} positions/s, {took[0] / took[1]:.1f}x")
