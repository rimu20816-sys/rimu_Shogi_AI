
import json
from pathlib import Path
from collections import defaultdict, Counter

import shogi
from kif_reader import read_all_kif


OUTPUT_PATH = Path(__file__).resolve().parent / "position_feature_style.json"


def normalize_square(square, color):
    """先手・後手の向きを統一"""
    if color == shogi.WHITE:
        square = 80 - square

    return shogi.SQUARE_NAMES[square]


def get_features(board, color):
    """局面から棋風分析に使う特徴を取り出す"""

    features = []

    # ① 手数による局面の大まかな分類
    if board.move_number <= 20:
        phase = "序盤"
    elif board.move_number <= 50:
        phase = "中盤"
    else:
        phase = "終盤"

    features.append("phase:" + phase)

    # ② 玉の位置
    for square in range(81):
        piece = board.piece_at(square)

        if piece and piece.piece_type == shogi.KING:
            if piece.color == color:
                king_square = normalize_square(square, color)
                features.append("king:" + king_square)

    # ③ 飛車・角の位置
    for square in range(81):
        piece = board.piece_at(square)

        if piece is None or piece.color != color:
            continue

        square_name = normalize_square(square, color)

        if piece.piece_type == shogi.ROOK:
            features.append("rook:" + square_name)

        elif piece.piece_type == shogi.BISHOP:
            features.append("bishop:" + square_name)

    # ④ 持ち駒
    hand = board.pieces_in_hand[color]

    for piece_type, count in hand.items():
        if count > 0:
            features.append(
                f"hand:{piece_type}:{min(count, 2)}"
            )

    # ⑤ 盤上の駒の数
    own_count = 0
    enemy_count = 0

    for square in range(81):
        piece = board.piece_at(square)

        if piece is None:
            continue

        if piece.color == color:
            own_count += 1
        else:
            enemy_count += 1

    features.append(
        "own_pieces:" + str(own_count // 5)
    )
    features.append(
        "enemy_pieces:" + str(enemy_count // 5)
    )

    return features


def get_move_key(board, move, color):
    """指し手を先手・後手共通の形式にする"""

    if move.from_square is None:
        piece_name = shogi.PIECE_SYMBOLS[move.drop_piece_type].upper()
    else:
        piece = board.piece_at(move.from_square)

        if piece is None:
            return None

        piece_name = piece.symbol().upper()

    destination = normalize_square(move.to_square, color)

    return (
        f"{piece_name}:"
        f"{destination}:"
        f"{int(move.promotion)}"
    )


def build_model(records):
    """特徴ごとに指し手の傾向を集計"""

    model = defaultdict(Counter)

    for record in records:
        board = shogi.Board(record["sfen"])
        move = shogi.Move.from_usi(record["move"])
        color = record["turn"]

        features = get_features(board, color)
        move_key = get_move_key(board, move, color)

        if move_key is None:
            continue

        for feature in features:
            model[feature][move_key] += 1

    return model


def main():
    print("局面特徴型の棋風モデルを作成します")

    records = read_all_kif()

    if not records:
        print("棋譜データがありません")
        return

    model = build_model(records)

    output = {
        "target": "cyame_",
        "game_count": len(set(r["game"] for r in records)),
        "total_moves": len(records),
        "feature_count": len(model),
        "features": {}
    }

    for feature, moves in model.items():
        total = sum(moves.values())

        output["features"][feature] = {
            "total": total,
            "moves": [
                {
                    "move": move,
                    "count": count,
                    "rate": round(count / total * 100, 2)
                }
                for move, count in moves.most_common()
            ]
        }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as file:
        json.dump(
            output,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("\n===== 局面特徴型棋風モデル =====")
    print(f"対局数: {output['game_count']}局")
    print(f"指し手数: {output['total_moves']}手")
    print(f"特徴の種類: {output['feature_count']}種類")
    print(f"保存先: {OUTPUT_PATH}")
    print("作成完了！")


if __name__ == "__main__":
    main()
