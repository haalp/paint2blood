"""Lets sunfish.py play its port, both with the same time for every move.
usage: match.py ORIGINAL ENGINE MILLISECONDS OPENINGS [LOG]"""
import json, subprocess, sys, time

sys.path.insert(0, sys.argv[1])
import sunfish
from compare import replayed, shown

OPENINGS = ["e2e4 e7e5 g1f3 b8c6", "e2e4 c7c5 g1f3 d7d6", "d2d4 d7d5 c2c4 e7e6", "d2d4 g8f6 c2c4 g7g6", "e2e4 e7e6 d2d4 d7d5",
            "e2e4 c7c6 d2d4 d7d5", "c2c4 e7e5 b1c3 g8f6", "g1f3 d7d5 g2g3 g8f6", "e2e4 d7d5 e4d5 d8d5", "d2d4 f7f5 g2g3 g8f6"]
ms = int(sys.argv[3])


class Python:
    name = "Python"

    def __init__(self):
        self.searcher = sunfish.Searcher()
        sunfish.pst["K"] = sunfish.K_MID

    def move(self, moves):
        """The choice sunfish's own loop makes, with a fixed time."""
        s, history = self.searcher, replayed(moves)
        began = time.time()
        s.deadline = s.soft = began + ms / 1000
        best, cand, d0 = None, None, 1
        try:
            for depth, gamma, score, m in s.search(history):
                if depth > d0:
                    best, d0, cand = cand or best, depth, None
                if score >= gamma and m:
                    cand, value = m, score
        except sunfish.Stop:
            pass
        m = best or cand
        return shown(m, len(moves) % 2), d0 - 1, s.nodes


class Blood:
    name = "Blood"

    def __init__(self):
        self.p = subprocess.Popen([sys.argv[2]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def move(self, moves):
        self.p.stdin.write(f"position startpos moves {' '.join(moves)}\ngo movetime {ms}\n")
        self.p.stdin.flush()
        depth = nodes = 0
        while True:
            w = self.p.stdout.readline().split()
            if w[0] == "bestmove":
                return w[1], depth - 1, nodes
            if w[1] == "depth":
                depth = int(w[2])
            else:
                nodes = int(w[2])


def play(white, black, opening):
    moves, log, seen = opening.split(), [], {}
    while True:
        here = replayed(moves)[-1]
        legal = [shown(m, len(moves) % 2) for m in here.gen_moves() if not here.move(m).king_capture()]
        mover, other = (black, white) if len(moves) % 2 else (white, black)
        if not legal:
            return (other.name if here.rotate(nullmove=True).king_capture() else "draw"), moves, log
        spot = (here.board, here.wc, here.bc, here.ep, len(moves) % 2)
        seen[spot] = seen.get(spot, 0) + 1
        if seen[spot] == 3 or len(moves) > 300:
            return "draw", moves, log
        move, depth, nodes = mover.move(moves)
        assert move in legal, (mover.name, move, moves)
        log.append([mover.name, move, depth, nodes])
        moves.append(move)


if __name__ == "__main__":
    total = {"Blood": 0, "Python": 0, "draw": 0}
    for opening in OPENINGS[:int(sys.argv[4])]:
        for blood_white in (True, False):
            a, b = Blood(), Python()
            won, moves, log = play(*((a, b) if blood_white else (b, a)), opening)
            a.p.kill()
            total[won] += 1
            visited = {n: sum(x[3] for x in log if x[0] == n) / max(sum(x[0] == n for x in log), 1) for n in ("Blood", "Python")}
            print(f"{'Blood' if blood_white else 'Python'} is white: {won} in {len(moves)} plies, {visited['Blood']:,.0f} positions a move to {visited['Python']:,.0f}. {total}", flush=True)
            if len(sys.argv) > 5:
                with open(sys.argv[5], "a") as f:
                    f.write(json.dumps({"blood_white": blood_white, "won": won, "moves": moves, "log": log}) + "\n")
