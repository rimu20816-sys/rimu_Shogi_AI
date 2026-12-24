
from pathlib import Path
import shogi
import shogi.KIF

# 棋譜フォルダ
KIF_DIR = Path(__file__).resolve().parent / "kif" / "player1"
TARGET_PLAYER = "cyame_"


def read_kif_file(file_path):
    """cyame_本人の指し手だけを読み込む"""

    try:
        kif = shogi.KIF.Parser.parse_file(str(file_path))

        if not kif:
            return None

        game = kif[0]
        moves = game["moves"]

        black_name = game["names"][shogi.BLACK]
        white_name = game["names"][shogi.WHITE]

        if black_name == TARGET_PLAYER:
            target_turn = shogi.BLACK
        elif white_name == TARGET_PLAYER:
            target_turn = shogi.WHITE
        else:
            print(f"対象者が見つかりません: {file_path.name}")
            return None

        board = shogi.Board()
        records = []

        for ply, usi_move in enumerate(moves, start=1):

            if board.turn == target_turn:
                records.append({
                    "sfen": board.sfen(),
                    "move": usi_move,
                    "turn": board.turn,
                    "game": file_path.name,
                    "move_number": (ply + 1) // 2
                })

            board.push_usi(usi_move)

        return records

    except Exception as e:
        print(f"読み込み失敗: {file_path.name}")
        print(e)
        return None


def read_all_kif():
    """フォルダ内の棋譜をすべて読み込む"""

    all_records = []
    files = list(KIF_DIR.glob("*.kif"))

    print(f"棋譜ファイル数: {len(files)}")

    for file_path in files:
        records = read_kif_file(file_path)

        if records:
            all_records.extend(records)
            print(f"読み込み成功: {file_path.name}")
            print(f"cyame_の指し手数: {len(records)}")
        else:
            print(f"読み込み対象なし: {file_path.name}")

    print(f"合計指し手数: {len(all_records)}")

    return all_records


if __name__ == "__main__":
    records = read_all_kif()
