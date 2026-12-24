
import traceback
import json
from pathlib import Path

import streamlit as st
import shogi

from engine import get_candidates
from kif_reader import read_all_kif
from style_evaluator import build_style_model, select_style_move


# =========================================================
# 基本設定
# =========================================================

BASE_DIR = Path(__file__).resolve().parent

st.set_page_config(
    page_title="凌夢将棋AI",
    page_icon="♟",
    layout="wide"
)


# =========================================================
# 棋風モデル読み込み
# =========================================================

@st.cache_resource
def load_models():
    records = read_all_kif()
    basic_model, feature_model = build_style_model(records)

    feature_path = BASE_DIR / "position_feature_style.json"

    if feature_path.exists():
        with open(feature_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        features = data.get("features", {})

        for feature, info in features.items():
            moves = info.get("moves", [])

            feature_model[feature] = {
                item["move"]: item["count"]
                for item in moves
            }

    game_count = len(set(
        record.get("game")
        for record in records
        if record.get("game") is not None
    ))

    move_count = len(records)

    return basic_model, feature_model, game_count, move_count


try:
    basic_model, feature_model, game_count, move_count = load_models()
    model_error = None

except Exception as e:
    basic_model = {}
    feature_model = {}
    game_count = 0
    move_count = 0
    model_error = str(e)

    print("\n========== MODEL ERROR ==========")
    traceback.print_exc()
    print("=================================\n")


# =========================================================
# セッション状態
# =========================================================

if "board" not in st.session_state:
    st.session_state.board = shogi.Board()

if "selected" not in st.session_state:
    st.session_state.selected = None

if "selected_hand" not in st.session_state:
    st.session_state.selected_hand = None

if "pending_promotion" not in st.session_state:
    st.session_state.pending_promotion = None

if "message" not in st.session_state:
    st.session_state.message = "あなたの番です"

if "game_over" not in st.session_state:
    st.session_state.game_over = False

if "last_move" not in st.session_state:
    st.session_state.last_move = None

if "ai_pending" not in st.session_state:
    st.session_state.ai_pending = False

if "ai_waiting_display" not in st.session_state:
    st.session_state.ai_waiting_display = False


board = st.session_state.board


# =========================================================
# 駒の表示
# =========================================================

PIECE_NAMES = {
    shogi.PAWN: "歩",
    shogi.LANCE: "香",
    shogi.KNIGHT: "桂",
    shogi.SILVER: "銀",
    shogi.GOLD: "金",
    shogi.BISHOP: "角",
    shogi.ROOK: "飛",
    shogi.KING: "玉",

    shogi.PROM_PAWN: "と",
    shogi.PROM_LANCE: "成香",
    shogi.PROM_KNIGHT: "成桂",
    shogi.PROM_SILVER: "成銀",
    shogi.PROM_BISHOP: "馬",
    shogi.PROM_ROOK: "龍",
}


def get_piece_text(piece):
    if piece is None:
        return ""

    return PIECE_NAMES.get(piece.piece_type, "?")


# =========================================================
# 持ち駒表示
# =========================================================

HAND_NAMES = {
    shogi.PAWN: "歩",
    shogi.LANCE: "香",
    shogi.KNIGHT: "桂",
    shogi.SILVER: "銀",
    shogi.GOLD: "金",
    shogi.BISHOP: "角",
    shogi.ROOK: "飛",
}


def get_hand_text(color):
    hand = board.pieces_in_hand[color]
    result = []

    for piece_type, name in HAND_NAMES.items():
        count = hand[piece_type]

        if count > 0:
            result.append(f"{name}{count}")

    if not result:
        return "なし"

    return "　".join(result)


# =========================================================
# 対局処理
# =========================================================

def make_move(move):
    if isinstance(move, str):
        move = shogi.Move.from_usi(move)

    board.push(move)

    st.session_state.last_move = move.usi()
    st.session_state.selected = None
    st.session_state.selected_hand = None
    st.session_state.pending_promotion = None

    # AIの表示待ち状態をリセット
    st.session_state.ai_waiting_display = False

    if board.is_checkmate():
        st.session_state.game_over = True
        st.session_state.message = "詰みです。対局終了！"

    elif board.is_stalemate():
        st.session_state.game_over = True
        st.session_state.message = (
            "持将棋ではなく、合法手がありません。対局終了です。"
        )

    else:
        st.session_state.message = "対局中"
# =========================================================
# AIの指し手
# =========================================================

def ai_move():
    if st.session_state.game_over:
        return

    if board.turn != shogi.WHITE:
        return

    st.session_state.message = "凌夢将棋AIが考えています..."

    try:
        print("\n========== AI THINKING ==========")
        print("現在の局面:", board.sfen())

        # エンジンから候補手を取得
        candidates = get_candidates(
            "sfen " + board.sfen(),
            movetime_ms=1500,
            multipv=5
        )

        print("候補手取得完了")
        print("候補手:", candidates)

        if not candidates:
            st.session_state.game_over = True
            st.session_state.message = (
                "AIの候補手を取得できませんでした"
            )
            return

        # 棋風モデルで指し手を選択
        best_move = select_style_move(
            board,
            candidates,
            basic_model,
            feature_model
        )

        print("選択された指し手:", best_move)

        if best_move is None:
            st.session_state.game_over = True
            st.session_state.message = (
                "AIの指し手を決定できませんでした"
            )
            return

        # AIの指し手を盤面に反映
        make_move(best_move)

        if board.is_checkmate():
            st.session_state.message = "凌夢将棋AIの勝ちです"
        else:
            st.session_state.message = "あなたの番です"

        print("AIの指し手完了")
        print("=================================\n")

    except Exception as e:
        error_detail = traceback.format_exc()

        print("\n========== AI ERROR ==========")
        print(error_detail)
        print("==============================\n")

        st.session_state.message = f"AIエラー: {e}"
        st.session_state.game_over = True

        st.error(f"AIエラー: {e}")
        st.code(error_detail)


# =========================================================
# 対局リセット
# =========================================================

def reset_game():
    st.session_state.board = shogi.Board()
    st.session_state.selected = None
    st.session_state.selected_hand = None
    st.session_state.pending_promotion = None
    st.session_state.message = "あなたの番です"
    st.session_state.game_over = False
    st.session_state.last_move = None
    st.session_state.ai_pending = False
    st.session_state.ai_waiting_display = False


# =========================================================
# CSS デザイン
# =========================================================

st.markdown("""
<style>

/* 全体 */

.stApp {
    background:
        radial-gradient(circle at top, #29231a 0%, #11100e 48%, #080808 100%);
    color: #f5e7c1;
}

/* タイトル */

.main-title {
    text-align: center;
    font-size: 42px;
    font-weight: 900;
    letter-spacing: 5px;
    color: #e8c46b;
    text-shadow: 0 0 15px rgba(218, 174, 75, 0.35);
    margin-bottom: 0;
}

.sub-title {
    text-align: center;
    color: #a99a76;
    letter-spacing: 3px;
    font-size: 12px;
    margin-bottom: 25px;
}

/* パネル */

.panel {
    background: linear-gradient(145deg, #211d17, #11100d);
    border: 1px solid #70582b;
    border-radius: 12px;
    padding: 16px;
    margin-bottom: 15px;
    box-shadow: 0 5px 18px rgba(0,0,0,0.45);
}

.panel-title {
    color: #d9b75e;
    font-size: 16px;
    font-weight: bold;
    letter-spacing: 2px;
    margin-bottom: 8px;
}

/* 説明文字 */

.info-text {
    color: #d2c5a5;
    font-size: 14px;
}

/* 将棋盤の外枠 */

.st-key-shogi_board {
    background: linear-gradient(135deg, #5a351b, #24170e);
    border: 7px solid #9b6b34;
    border-radius: 5px;
    padding: 8px;
    box-shadow:
        0 0 0 2px #d5ad62,
        0 10px 30px rgba(0,0,0,0.65);
}

/* 盤のマス */

[class*="st-key-empty_square_"] button,
[class*="st-key-piece_square_"] button,
[class*="st-key-selected_piece_square_"] button,
[class*="st-key-legal_empty_square_"] button,
[class*="st-key-legal_piece_square_"] button,
[class*="st-key-legal_drop_empty_square_"] button {

    min-height: 57px !important;
    height: 57px !important;
    width: 100% !important;

    border-radius: 2px !important;

    background:
        linear-gradient(
            135deg,
            #e0b978 0%,
            #c99755 45%,
            #b77c3c 100%
        ) !important;

    border: 1px solid #805126 !important;

    color: #241408 !important;

    box-shadow:
        inset 1px 1px 3px rgba(255,255,255,0.3),
        inset -2px -2px 4px rgba(75,35,10,0.25);

    font-weight: 900 !important;
    font-size: 23px !important;

    padding: 0 !important;
    margin: 0 !important;

    transition: all 0.12s ease;
}

/* 空マスは盤面の木目 */

[class*="st-key-empty_square_"] button {
    background:
        linear-gradient(
            135deg,
            #d4a66a,
            #c18c50,
            #b77b3f
        ) !important;

    border: 1px solid rgba(105, 61, 25, 0.7) !important;
    box-shadow: inset 0 0 5px rgba(90, 45, 10, 0.2);
}

/* 駒の五角形風デザイン */

[class*="st-key-piece_square_"] button,
[class*="st-key-selected_piece_square_"] button,
[class*="st-key-legal_piece_square_"] button {

    clip-path: polygon(
        8% 0%,
        92% 0%,
        100% 18%,
        86% 100%,
        14% 100%,
        0% 18%
    );

    border: 2px solid #68421e !important;

    background:
        linear-gradient(
            145deg,
            #fff0c5 0%,
            #e5c58c 50%,
            #c69b5c 100%
        ) !important;

    color: #271609 !important;

    font-weight: 900 !important;
    font-size: 23px !important;

    text-shadow: 0 1px 1px rgba(255,255,255,0.5);
}

/* 後手の駒を180度回転 */

[class*="st-key-piece_square_white_"] button,
[class*="st-key-legal_piece_square_white_"] button {
    transform: rotate(180deg) !important;
}

/* 選択中の駒：金色に発光 */

[class*="st-key-selected_piece_square_"] button {

    background:
        linear-gradient(
            145deg,
            #fffbd0,
            #ffe36a,
            #e9a91b
        ) !important;

    border: 3px solid #fff0a0 !important;

    color: #241408 !important;

    box-shadow:
        0 0 8px #ffe66b,
        0 0 18px #ffcf33,
        0 0 28px rgba(255, 193, 40, 0.7),
        inset 0 0 10px #fff8c7 !important;

    transform: scale(1.03);
}

/* 移動可能なマス：グレーに発光 */

[class*="st-key-legal_empty_square_"] button,
[class*="st-key-legal_piece_square_"] button,
[class*="st-key-legal_drop_empty_square_"] button {

    background:
        linear-gradient(
            145deg,
            #d8d8d8,
            #999999,
            #777777
        ) !important;

    border: 2px solid #eeeeee !important;

    box-shadow:
        0 0 5px rgba(230,230,230,0.8),
        0 0 12px rgba(200,200,200,0.55),
        inset 0 0 8px rgba(255,255,255,0.5) !important;

    color: #222222 !important;
}

/* 後手の合法移動先の駒は向きを維持 */

[class*="st-key-legal_piece_square_white_"] button {
    transform: rotate(180deg) !important;
}

/* 持ち駒選択中 */

[class*="st-key-selected_hand_piece_"] button {
    background: linear-gradient(145deg, #fffbd0, #ffe36a, #e9a91b) !important;
    color: #241408 !important;
    border: 2px solid #fff0a0 !important;
    box-shadow: 0 0 8px #ffe66b, 0 0 16px rgba(255, 193, 40, 0.7) !important;
}

[class*="st-key-hand_piece_"] button,
[class*="st-key-selected_hand_piece_"] button {
    min-height: 42px;
    font-weight: 900;
}

/* ボタン */

.stButton > button {
    border-radius: 8px;
    background: linear-gradient(145deg, #b88b3d, #73501e);
    color: #fff4d4;
    border: 1px solid #d8b66b;
    font-weight: bold;
    transition: 0.2s;
}

.stButton > button:hover {
    border-color: #ffe6a0;
    color: white;
    box-shadow: 0 0 10px rgba(218,174,75,0.4);
}

/* サイドバー */

[data-testid="stSidebar"] {
    background: #15120e;
    border-right: 1px solid #70582b;
}

/* スマホ対応 */

@media (max-width: 800px) {

    [class*="st-key-empty_square_"] button,
    [class*="st-key-piece_square_"] button,
    [class*="st-key-selected_piece_square_"] button,
    [class*="st-key-legal_empty_square_"] button,
    [class*="st-key-legal_piece_square_"] button,
    [class*="st-key-legal_drop_empty_square_"] button {

        min-height: 38px !important;
        height: 38px !important;
        font-size: 16px !important;
    }

    .main-title {
        font-size: 28px;
    }
}

</style>
""", unsafe_allow_html=True)


# =========================================================
# タイトル
# =========================================================

st.markdown(
    '<div class="main-title">凌夢将棋AI</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="sub-title">RYUMU SHOGI INTELLIGENCE</div>',
    unsafe_allow_html=True
)


# =========================================================
# 成る・成らないの選択
# =========================================================

if st.session_state.pending_promotion is not None:
    st.warning("この駒は成ることができます。")
    promote_col, normal_col = st.columns(2)

    with promote_col:
        if st.button("成る", key="choose_promote", use_container_width=True):
            pending = st.session_state.pending_promotion
            move = next(
                move for move in board.legal_moves
                if move.from_square == pending["from_square"]
                and move.to_square == pending["to_square"]
                and move.promotion
            )
            make_move(move)
            if not st.session_state.game_over and board.turn == shogi.WHITE:
                st.session_state.ai_pending = True
                st.session_state.message = "凌夢将棋AIが考えています..."
            st.rerun()

    with normal_col:
        if st.button("成らない", key="choose_no_promote", use_container_width=True):
            pending = st.session_state.pending_promotion
            move = next(
                move for move in board.legal_moves
                if move.from_square == pending["from_square"]
                and move.to_square == pending["to_square"]
                and not move.promotion
            )
            make_move(move)
            if not st.session_state.game_over and board.turn == shogi.WHITE:
                st.session_state.ai_pending = True
                st.session_state.message = "凌夢将棋AIが考えています..."
            st.rerun()


# =========================================================
# メインレイアウト
# =========================================================

left, right = st.columns([3, 1])


# =========================================================
# 将棋盤
# =========================================================

with left:

    st.markdown(
        '<div class="panel-title">対局盤</div>',
        unsafe_allow_html=True
    )

    # 後手の持ち駒

    st.markdown(
        f"""
        <div class="panel">
            <div class="panel-title">後手　凌夢将棋AI</div>
            <div class="info-text">{get_hand_text(shogi.WHITE)}</div>
        </div>
        """,
        unsafe_allow_html=True
    )

    # 合法手の移動先

    selected = st.session_state.selected
    selected_hand = st.session_state.selected_hand
    legal_destinations = set()
    legal_drop_destinations = set()

    if selected is not None:
        legal_destinations = {
            move.to_square
            for move in board.legal_moves
            if move.from_square == selected
        }

    if selected_hand is not None:
        legal_drop_destinations = {
            move.to_square
            for move in board.legal_moves
            if move.from_square is None
            and move.drop_piece_type == selected_hand
        }

    # 盤面

    with st.container(key="shogi_board"):

        for row in range(9):

            cols = st.columns(9, gap="small")

            for col in range(9):

                # 盤面の向きは現在の設定を維持
                square = shogi.SQUARES[row * 9 + col]

                piece = board.piece_at(square)
                piece_text = get_piece_text(piece)

                with cols[col]:

                    # 駒があるマス

                    if piece is not None:

                        piece_color = (
                            "black"
                            if piece.color == shogi.BLACK
                            else "white"
                        )

                        if square == selected:
                            container_key = (
                                f"selected_piece_square_{square}"
                            )

                        elif square in legal_destinations:
                            container_key = (
                                f"legal_piece_square_{piece_color}_{square}"
                            )

                        else:
                            container_key = (
                                f"piece_square_{piece_color}_{square}"
                            )

                        with st.container(key=container_key):

                            clicked = st.button(
                                piece_text,
                                key=f"sq_{square}",
                                use_container_width=True,
                                disabled=(
                                    board.turn != shogi.BLACK
                                    or st.session_state.game_over
                                    or st.session_state.ai_pending
                                    or st.session_state.pending_promotion is not None
                                )
                            )

                    # 空マス

                    else:

                        if square in legal_drop_destinations:
                            container_key = (
                                f"legal_drop_empty_square_{square}"
                            )

                        elif square in legal_destinations:
                            container_key = (
                                f"legal_empty_square_{square}"
                            )

                        else:
                            container_key = (
                                f"empty_square_{square}"
                            )

                        with st.container(key=container_key):

                            clicked = st.button(
                                " ",
                                key=f"sq_{square}",
                                use_container_width=True,
                                disabled=(
                                    board.turn != shogi.BLACK
                                    or st.session_state.game_over
                                    or st.session_state.ai_pending
                                    or st.session_state.pending_promotion is not None
                                )
                            )

                    # クリック処理

                    if clicked:

                        # 持ち駒を選択中なら、その駒を打つ
                        if st.session_state.selected_hand is not None:

                            drop_move = next(
                                (
                                    move for move in board.legal_moves
                                    if move.from_square is None
                                    and move.drop_piece_type == st.session_state.selected_hand
                                    and move.to_square == square
                                ),
                                None
                            )

                            if drop_move is not None:
                                make_move(drop_move)

                                if not st.session_state.game_over and board.turn == shogi.WHITE:
                                    st.session_state.ai_pending = True
                                    st.session_state.message = "凌夢将棋AIが考えています..."

                            elif piece is not None and piece.color == shogi.BLACK:
                                st.session_state.selected_hand = None
                                st.session_state.selected = square
                            else:
                                st.session_state.selected_hand = None
                                st.session_state.selected = None

                        # 通常の盤上の駒を選択・移動
                        elif st.session_state.selected is None:

                            if piece is not None and piece.color == shogi.BLACK:
                                st.session_state.selected = square

                        else:
                            selected_square = st.session_state.selected
                            legal_moves = [
                                move for move in board.legal_moves
                                if move.from_square == selected_square
                                and move.to_square == square
                            ]

                            if legal_moves:
                                promote_move = next(
                                    (move for move in legal_moves if move.promotion),
                                    None
                                )
                                normal_move = next(
                                    (move for move in legal_moves if not move.promotion),
                                    None
                                )

                                # 成る・成らないの両方が合法な場合だけ選択を出す
                                if promote_move is not None and normal_move is not None:
                                    st.session_state.pending_promotion = {
                                        "from_square": selected_square,
                                        "to_square": square,
                                    }
                                else:
                                    make_move(legal_moves[0])

                                    if not st.session_state.game_over and board.turn == shogi.WHITE:
                                        st.session_state.ai_pending = True
                                        st.session_state.message = "凌夢将棋AIが考えています..."

                            elif piece is not None and piece.color == shogi.BLACK:
                                st.session_state.selected = square
                            else:
                                st.session_state.selected = None

                        st.rerun()

    # 先手の持ち駒：クリックして選択

    st.markdown('<div class="panel-title">先手　あなたの持ち駒</div>', unsafe_allow_html=True)

    hand = board.pieces_in_hand[shogi.BLACK]
    hand_columns = st.columns(len(HAND_NAMES))

    for (piece_type, name), hand_col in zip(HAND_NAMES.items(), hand_columns):
        count = hand[piece_type]

        with hand_col:
            if count > 0:
                hand_key = (
                    f"selected_hand_piece_{piece_type}"
                    if st.session_state.selected_hand == piece_type
                    else f"hand_piece_{piece_type}"
                )

                with st.container(key=hand_key):
                    if st.button(
                        f"{name} ×{count}",
                        key=f"hand_select_{piece_type}",
                        use_container_width=True,
                        disabled=(
                            board.turn != shogi.BLACK
                            or st.session_state.game_over
                            or st.session_state.ai_pending
                        )
                    ):
                        st.session_state.selected = None
                        if st.session_state.selected_hand == piece_type:
                            st.session_state.selected_hand = None
                        else:
                            st.session_state.selected_hand = piece_type
                        st.rerun()

    if st.session_state.selected_hand is not None:
        st.info(
            f"{HAND_NAMES[st.session_state.selected_hand]}を選択中：グレーに光るマスをクリックしてください。"
        )

    st.markdown(
        f'<div class="info-text">持ち駒：{get_hand_text(shogi.BLACK)}</div>',
        unsafe_allow_html=True
    )


# =========================================================
# 右側パネル
# =========================================================

with right:

    st.markdown(
        """
        <div class="panel">
            <div class="panel-title">対局情報</div>
        </div>
        """,
        unsafe_allow_html=True
    )

    if board.turn == shogi.BLACK:
        turn_text = "あなたの番"
    else:
        turn_text = "凌夢将棋AIの番"

    st.markdown(
        f"""
        <div class="panel">
            <div class="panel-title">手番</div>
            <div class="info-text">{turn_text}</div>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.markdown(
        f"""
        <div class="panel">
            <div class="panel-title">手数</div>
            <div class="info-text">{board.move_number - 1} 手</div>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.markdown(
        f"""
        <div class="panel">
            <div class="panel-title">状態</div>
            <div class="info-text">{st.session_state.message}</div>
        </div>
        """,
        unsafe_allow_html=True
    )

    if board.is_check():
        st.warning("王手！")

    if st.session_state.game_over:
        st.error("対局終了")

    st.divider()

    if st.button("対局をリセット", use_container_width=True):
        reset_game()
        st.rerun()

    st.markdown(
        """
        <div class="panel">
            <div class="panel-title">棋風モデル</div>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.metric("学習棋譜", f"{game_count} 局")
    st.metric("学習手数", f"{move_count} 手")

    if model_error:
        st.warning(f"棋風モデル読み込みエラー: {model_error}")

    st.caption("YaneuraOu × 独自棋風モデル")
    st.caption("棋風優先モード")


# =========================================================
# AIの思考処理
# 人間の指し手を画面に表示してからAIを動かす
# =========================================================

@st.fragment(run_every="0.5s")
def ai_processing_fragment():

    if not st.session_state.ai_pending:
        return

    # 最初の実行ではAIを動かさず、画面更新を優先する
    if not st.session_state.ai_waiting_display:
        st.session_state.ai_waiting_display = True
        return

    # AIの二重実行を防止
    st.session_state.ai_pending = False

    with st.spinner("凌夢将棋AIが考えています..."):
        ai_move()

    st.session_state.ai_waiting_display = False

    # AIの指し手を画面に反映
    st.rerun(scope="app")


ai_processing_fragment()