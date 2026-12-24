
from collections import Counter, defaultdict

import shogi

from position_feature_style import (
    get_features,
    get_move_key
)


DROP_NAMES = {
    shogi.PAWN: "P",
    shogi.LANCE: "L",
    shogi.KNIGHT: "N",
    shogi.SILVER: "S",
    shogi.GOLD: "G",
    shogi.BISHOP: "B",
    shogi.ROOK: "R",
}

PROMOTED_TO_NORMAL = {
    shogi.PROM_PAWN: shogi.PAWN,
    shogi.PROM_LANCE: shogi.LANCE,
    shogi.PROM_KNIGHT: shogi.KNIGHT,
    shogi.PROM_SILVER: shogi.SILVER,
    shogi.PROM_BISHOP: shogi.BISHOP,
    shogi.PROM_ROOK: shogi.ROOK,
}


# =========================================================
# 棋風モデル作成
# =========================================================

def build_style_model(records):

    piece_totals = Counter()
    move_counts = Counter()
    destination_counts = Counter()

    feature_model = defaultdict(Counter)

    processed = 0
    skipped = 0

    for record in records:

        try:
            sfen = record.get("sfen")
            usi = record.get("move")

            if not sfen or not usi:
                skipped += 1
                continue

            # 指し手直前の局面を復元
            board = shogi.Board(sfen)

            # 指し手を復元
            move = shogi.Move.from_usi(usi)

            color = board.turn

            # 基本棋風の集計
            piece_symbol = get_piece_symbol(board, move)

            if piece_symbol is not None:

                to_square = normalize_square(
                    move.to_square,
                    color
                )

                if move.from_square is None:
                    from_square = "*"
                else:
                    from_square = normalize_square(
                        move.from_square,
                        color
                    )

                key = (
                    piece_symbol,
                    from_square,
                    to_square,
                    bool(move.promotion)
                )

                piece_totals[piece_symbol] += 1
                move_counts[key] += 1

                destination_counts[
                    (piece_symbol, to_square)
                ] += 1

            # 局面別棋風の集計
            features = get_features(board, color)
            move_key = get_move_key(board, move, color)

            if move_key is not None:

                for feature in features:
                    feature_model[feature][move_key] += 1

            processed += 1

        except Exception as e:
            skipped += 1
            continue

    basic_model = {
        "piece_totals": dict(piece_totals),
        "move_counts": dict(move_counts),
        "destination_counts": dict(destination_counts)
    }

    feature_model = {
        feature: dict(counts)
        for feature, counts in feature_model.items()
    }

    print("===== 棋風モデル作成結果 =====")
    print("集計成功:", processed)
    print("集計失敗:", skipped)
    print("基本棋風集計:", sum(piece_totals.values()))
    print("駒別集計:", dict(piece_totals))
    print("局面特徴数:", len(feature_model))

    return basic_model, feature_model


# =========================================================
# マスの正規化
# =========================================================

def normalize_square(square, color):

    name = shogi.SQUARE_NAMES[square]

    file_number = int(name[0])
    rank = name[1]

    if color == shogi.WHITE:
        file_number = 10 - file_number
        rank = chr(ord("a") + (ord("i") - ord(rank)))

    return f"{file_number}{rank}"


# =========================================================
# 移動する駒の種類
# =========================================================

def get_piece_symbol(board, move):

    if move.from_square is None:
        piece_type = move.drop_piece_type

    else:
        piece = board.piece_at(move.from_square)

        if piece is None:
            return None

        piece_type = piece.piece_type

    piece_type = PROMOTED_TO_NORMAL.get(
        piece_type,
        piece_type
    )

    return DROP_NAMES.get(piece_type)


# =========================================================
# 角の展開判定
# =========================================================

def bishop_is_developed(board, color):
    """
    角が展開済みかを判定する。
    piece_at() から駒情報を取得する。
    color_at() は使用しない。
    """

    for square in range(81):

        piece = board.piece_at(square)

        if piece is None:
            continue

        # 自分の角・馬だけを対象にする
        if piece.color != color:
            continue

        if piece.piece_type not in (
            shogi.BISHOP,
            shogi.PROM_BISHOP
        ):
            continue

        rank = shogi.SQUARE_NAMES[square][1]

        if color == shogi.BLACK and rank <= "c":
            return True

        if color == shogi.WHITE and rank >= "g":
            return True

    return False


# =========================================================
# 基本棋風スコア
# =========================================================

def get_style_score(board, move, color, model):

    if not model:
        return 0.0

    piece_symbol = get_piece_symbol(board, move)

    if piece_symbol is None:
        return 0.0

    to_square = normalize_square(
        move.to_square,
        color
    )

    if move.from_square is None:
        from_square = "*"
    else:
        from_square = normalize_square(
            move.from_square,
            color
        )

    key = (
        piece_symbol,
        from_square,
        to_square,
        bool(move.promotion)
    )

    piece_totals = model.get("piece_totals", {})
    move_counts = model.get("move_counts", {})
    destination_counts = model.get("destination_counts", {})

    total = piece_totals.get(piece_symbol, 0)

    if total == 0:
        return 0.0

    exact_rate = move_counts.get(key, 0) / total

    destination_rate = destination_counts.get(
        (piece_symbol, to_square),
        0
    ) / total

    return round(
        exact_rate * 70 + destination_rate * 30,
        2
    )


# =========================================================
# 局面別棋風スコア
# =========================================================

def get_position_feature_score(
    board,
    move,
    color,
    feature_model
):

    if not feature_model:
        return 0.0

    features = get_features(board, color)
    move_key = get_move_key(board, move, color)

    if move_key is None:
        return 0.0

    scores = []

    for feature in features:

        move_counts = feature_model.get(feature)

        if not move_counts:
            continue

        total = sum(move_counts.values())

        if total == 0:
            continue

        count = move_counts.get(move_key, 0)

        scores.append(count / total * 100)

    if not scores:
        return 0.0

    return round(
        sum(scores) / len(scores),
        2
    )


# =========================================================
# 棋風に合わせた指し手選択
# =========================================================

def select_style_move(
    board,
    candidates,
    model,
    feature_model=None
):

    if not candidates:
        raise RuntimeError("候補手がありません")

    legal_moves = {
        move.usi(): move
        for move in board.legal_moves
    }

    # 角の展開状態を確認
    bishop_ready = bishop_is_developed(
        board,
        board.turn
    )

    # 角の展開前は玉の移動を制限
    restrict_king = (
        not bishop_ready
        and not board.is_check()
    )

    usable_candidates = []

    for candidate in candidates:

        usi_move = candidate.get("move")

        if usi_move not in legal_moves:
            continue

        move = legal_moves[usi_move]

        moving_piece = (
            board.piece_at(move.from_square)
            if move.from_square is not None
            else None
        )

        if (
            restrict_king
            and moving_piece is not None
            and moving_piece.piece_type == shogi.KING
        ):
            continue

        usable_candidates.append(candidate)

    # 候補がなくなった場合は通常選択に戻す
    if not usable_candidates:
        usable_candidates = candidates

    scored_candidates = []

    for candidate in usable_candidates:

        usi_move = candidate.get("move")

        if usi_move not in legal_moves:
            continue

        move = legal_moves[usi_move]

        basic_score = get_style_score(
            board,
            move,
            board.turn,
            model
        )

        feature_score = get_position_feature_score(
            board,
            move,
            board.turn,
            feature_model
        )

        # 基本棋風40%、局面別棋風60%
        combined_score = (
            feature_score * 0.60
            + basic_score * 0.40
        )

        engine_score = candidate.get("score", 0)

        if not isinstance(engine_score, (int, float)):
            engine_score = 0

        scored_candidates.append({
            "move": usi_move,
            "basic_score": round(basic_score, 2),
            "feature_score": round(feature_score, 2),
            "style_score": round(combined_score, 2),
            "engine_score": engine_score
        })

    if not scored_candidates:
        raise RuntimeError("合法な候補手がありません")

    scored_candidates.sort(
        key=lambda x: (
            x["style_score"],
            x["engine_score"]
        ),
        reverse=True
    )

    return scored_candidates[0]["move"]
