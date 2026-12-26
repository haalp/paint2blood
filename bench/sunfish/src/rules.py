# The rules of sunfish.py as plain functions with types: methods take the position as `pos`, generators return lists,
# and the tables hold the values sunfish builds when it starts.
from typing import NamedTuple

PST_P: list[int] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 100, 100, 100, 100, 100, 100, 100, 100, 0, 0, 178, 183, 186, 173, 202, 182, 185, 190, 0, 0, 107, 129, 121, 144, 140, 131, 144, 107, 0, 0, 83, 116, 98, 115, 114, 100, 115, 87, 0, 0, 74, 103, 110, 109, 106, 101, 100, 77, 0, 0, 78, 109, 105, 89, 90, 98, 103, 81, 0, 0, 69, 108, 93, 63, 64, 86, 103, 69, 0, 0, 100, 100, 100, 100, 100, 100, 100, 100, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
PST_N: list[int] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 214, 227, 205, 205, 270, 225, 222, 210, 0, 0, 277, 274, 380, 244, 284, 342, 276, 266, 0, 0, 290, 347, 281, 354, 353, 307, 342, 278, 0, 0, 304, 304, 325, 317, 313, 321, 305, 297, 0, 0, 279, 285, 311, 301, 302, 315, 282, 280, 0, 0, 262, 290, 293, 302, 298, 295, 291, 266, 0, 0, 257, 265, 282, 280, 282, 280, 257, 260, 0, 0, 206, 257, 254, 256, 261, 245, 258, 211, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
PST_B: list[int] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 261, 242, 238, 244, 297, 213, 283, 270, 0, 0, 309, 340, 355, 278, 281, 351, 322, 298, 0, 0, 311, 359, 288, 361, 372, 310, 348, 306, 0, 0, 345, 337, 340, 354, 346, 345, 335, 330, 0, 0, 333, 330, 337, 343, 337, 336, 320, 327, 0, 0, 334, 345, 344, 335, 328, 345, 340, 335, 0, 0, 339, 340, 331, 326, 327, 326, 340, 336, 0, 0, 313, 322, 305, 308, 306, 305, 310, 310, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
PST_R: list[int] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 514, 508, 512, 483, 516, 512, 535, 529, 0, 0, 534, 508, 535, 546, 534, 541, 513, 539, 0, 0, 498, 514, 507, 512, 524, 506, 504, 494, 0, 0, 479, 484, 495, 492, 497, 475, 470, 473, 0, 0, 451, 444, 463, 458, 466, 450, 433, 449, 0, 0, 437, 451, 437, 454, 454, 444, 453, 433, 0, 0, 426, 441, 448, 453, 450, 436, 435, 426, 0, 0, 449, 455, 461, 484, 477, 461, 448, 447, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
PST_Q: list[int] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 935, 930, 921, 825, 998, 953, 1017, 955, 0, 0, 943, 961, 989, 919, 949, 1005, 986, 953, 0, 0, 927, 972, 961, 989, 1001, 992, 972, 931, 0, 0, 930, 913, 951, 946, 954, 949, 916, 923, 0, 0, 915, 914, 927, 924, 928, 919, 909, 907, 0, 0, 899, 923, 916, 918, 913, 918, 913, 902, 0, 0, 893, 911, 929, 910, 914, 914, 908, 891, 0, 0, 890, 899, 898, 916, 898, 893, 895, 887, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
K_MID: list[int] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 60004, 60054, 60047, 59901, 59901, 60060, 60083, 59938, 0, 0, 59968, 60010, 60055, 60056, 60056, 60055, 60010, 60003, 0, 0, 59938, 60012, 59943, 60044, 59933, 60028, 60037, 59969, 0, 0, 59945, 60050, 60011, 59996, 59981, 60013, 60000, 59951, 0, 0, 59945, 59957, 59948, 59972, 59949, 59953, 59992, 59950, 0, 0, 59953, 59958, 59957, 59921, 59936, 59968, 59971, 59968, 0, 0, 59996, 60003, 59986, 59950, 59943, 59982, 60013, 60004, 0, 0, 60017, 60030, 59997, 59986, 60006, 59999, 60040, 60018, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
K_END: list[int] = [59870, 59890, 59910, 59930, 59950, 59950, 59930, 59910, 59890, 59870, 59890, 59910, 59930, 59950, 59970, 59970, 59950, 59930, 59910, 59890, 59910, 59930, 59950, 59970, 59990, 59990, 59970, 59950, 59930, 59910, 59930, 59950, 59970, 59990, 60010, 60010, 59990, 59970, 59950, 59930, 59950, 59970, 59990, 60010, 60030, 60030, 60010, 59990, 59970, 59950, 59970, 59990, 60010, 60030, 60050, 60050, 60030, 60010, 59990, 59970, 59970, 59990, 60010, 60030, 60050, 60050, 60030, 60010, 59990, 59970, 59950, 59970, 59990, 60010, 60030, 60030, 60010, 59990, 59970, 59950, 59930, 59950, 59970, 59990, 60010, 60010, 59990, 59970, 59950, 59930, 59910, 59930, 59950, 59970, 59990, 59990, 59970, 59950, 59930, 59910, 59890, 59910, 59930, 59950, 59970, 59970, 59950, 59930, 59910, 59890, 59870, 59890, 59910, 59930, 59950, 59950, 59930, 59910, 59890, 59870]

A1, H1, A8, H8 = 91, 98, 21, 28
N, E, S, W = -10, 1, 10, -1


class Move(NamedTuple):
    i: int
    j: int
    prom: str


class Position(NamedTuple):
    board: str
    score: int
    wc: tuple[bool, bool]
    bc: tuple[bool, bool]
    ep: int
    kp: int


def directions(p: str) -> list[int]:
    if p == "P": return [N, N+N, N+W, N+E]
    if p == "N": return [N+N+E, E+N+E, E+S+E, S+S+E, S+S+W, W+S+W, W+N+W, N+N+W]
    if p == "B": return [N+E, S+E, S+W, N+W]
    if p == "R": return [N, E, S, W]
    return [N, E, S, W, N+E, S+E, S+W, N+W]


def pst(p: str, i: int, endgame: bool) -> int:
    if p == "P": return PST_P[i]
    if p == "N": return PST_N[i]
    if p == "B": return PST_B[i]
    if p == "R": return PST_R[i]
    if p == "Q": return PST_Q[i]
    if endgame: return K_END[i]
    return K_MID[i]


def gen_moves(pos: Position) -> list[Move]:
    moves: list[Move] = []
    for i, p in enumerate(pos.board):
        if p not in "PNBRQK":
            continue
        for d in directions(p):
            j = i
            while True:
                j += d
                q = pos.board[j]
                # Stay inside the board, and off friendly pieces
                if q in " \nPNBRQK": break
                # Pawn move, double move and capture
                if p == "P":
                    if d in (N, N + N) and q != ".": break
                    if d == N + N and (i < A1 + N or pos.board[i + N] != "."): break
                    if d in (N + W, N + E) and q == "." and j != pos.ep and abs(j - pos.kp) > 1: break
                    # If we move to the last row, we can be anything
                    if A8 <= j <= H8:
                        for prom in "NBRQ":
                            moves.append(Move(i, j, prom))
                        break
                # Move it
                moves.append(Move(i, j, ""))
                # Stop crawlers from sliding, and sliding after captures
                if p in "PNK" or q in "pnbrqk": break
                # Castling, by sliding the rook next to the king
                if i == A1 and pos.board[j + E] == "K" and pos.wc[0]: moves.append(Move(j + E, j + W, ""))
                if i == H1 and pos.board[j + W] == "K" and pos.wc[1]: moves.append(Move(j + W, j + E, ""))
    return moves


def rotate(pos: Position, nullmove: bool) -> Position:
    return Position(pos.board[::-1].swapcase(), -pos.score, pos.bc, pos.wc,
                    119 - pos.ep if pos.ep and not nullmove else 0,
                    119 - pos.kp if pos.kp and not nullmove else 0)


def put(board: str, i: int, p: str) -> str:
    return board[:i] + p + board[i + 1:]


def value(pos: Position, move: Move, endgame: bool) -> int:
    i, j, prom = move.i, move.j, move.prom
    p, q = pos.board[i], pos.board[j]
    # Actual move
    score = pst(p, j, endgame) - pst(p, i, endgame)
    # Capture
    if q in "pnbrqk": score += pst(q.upper(), 119 - j, endgame)
    # Castling check detection
    if abs(j - pos.kp) < 2: score += pst("K", 119 - j, endgame)
    # Castling
    if p == "K" and abs(i - j) == 2:
        score += pst("R", (i + j) // 2, endgame)
        score -= pst("R", A1 if j < i else H1, endgame)
    # Special pawn stuff
    if p == "P":
        if A8 <= j <= H8: score += pst(prom, j, endgame) - pst("P", j, endgame)
        if j == pos.ep: score += pst("P", 119 - (j + S), endgame)
    return score


def apply(pos: Position, move: Move, endgame: bool) -> Position:
    i, j, prom = move.i, move.j, move.prom
    # Copy variables and reset ep and kp
    p, board, wc, bc, ep, kp = pos.board[i], pos.board, pos.wc, pos.bc, 0, 0
    score = pos.score + value(pos, move, endgame)
    # Actual move
    board = put(board, j, board[i])
    board = put(board, i, ".")
    # Castling rights, we move the rook or capture the opponent's
    wc = (wc[0] and i != A1, wc[1] and i != H1)
    bc = (bc[0] and j != H8, bc[1] and j != A8)
    # Castling
    if p == "K":
        wc = (False, False)
        if abs(j - i) == 2:
            kp = (i + j) // 2
            board = put(board, A1 if j < i else H1, ".")
            board = put(board, kp, "R")
    # Pawn promotion, double move and en passant capture
    if p == "P":
        if A8 <= j <= H8: board = put(board, j, prom)
        if j - i == 2 * N: ep = i + N
        if j == pos.ep: board = put(board, j + S, ".")
    # We rotate the returned position, so it's ready for the next player
    return rotate(Position(board, score, wc, bc, ep, kp), False)


def king_capture(pos: Position) -> bool:
    return any(pos.board[m.j] == "k" or abs(m.j - pos.kp) < 2 for m in gen_moves(pos))
