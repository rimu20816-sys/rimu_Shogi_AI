
import subprocess
from pathlib import Path

# エンジンの保存場所
BASE_DIR = Path(__file__).resolve().parent
ENGINE_DIR = BASE_DIR / "engine"
ENGINE_PATH = ENGINE_DIR / "YaneuraOu_NNUE_halfKP256-V830Git_ZEN2.exe"


def get_candidates(position, movetime_ms=1000, multipv=10):
    """
    YaneuraOuから複数の候補手を取得する。
    position: "startpos" または "sfen ..."
    multipv: 候補手の数
    """

    if not ENGINE_PATH.exists():
        raise FileNotFoundError(
            f"エンジンが見つかりません: {ENGINE_PATH}"
        )

    process = subprocess.Popen(
        [str(ENGINE_PATH)],
        cwd=str(ENGINE_DIR),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1
    )

    def send(command):
        process.stdin.write(command + "\n")
        process.stdin.flush()

    def wait_for(target):
        while True:
            line = process.stdout.readline()

            if line == "":
                raise RuntimeError(
                    f"エンジンが終了しました。待機対象: {target}"
                )

            if target in line:
                return line.strip()

    candidates = {}

    try:
        send("usi")
        wait_for("usiok")

        send(f"setoption name MultiPV value {multipv}")

        send("isready")
        wait_for("readyok")

        send("position " + position)
        send(f"go movetime {movetime_ms}")

        while True:
            line = process.stdout.readline()

            if line == "":
                raise RuntimeError("エンジンが終了しました")

            line = line.strip()

            if line.startswith("info ") and " pv " in line:
                parts = line.split()

                try:
                    multipv_index = parts.index("multipv")
                    pv_index = parts.index("pv")

                    rank = int(parts[multipv_index + 1])
                    move = parts[pv_index + 1]

                    score = None

                    if "score" in parts:
                        score_index = parts.index("score")
                        score_type = parts[score_index + 1]
                        score_value = int(parts[score_index + 2])

                        if score_type == "cp":
                            score = score_value
                        elif score_type == "mate":
                            score = f"mate {score_value}"

                    candidates[rank] = {
                        "move": move,
                        "score": score
                    }

                except (ValueError, IndexError):
                    pass

            if line.startswith("bestmove"):
                break

        return [
            candidates[rank]
            for rank in sorted(candidates)
        ]

    finally:
        if process.poll() is None:
            send("quit")
            process.wait(timeout=5)


def get_bestmove(position, movetime_ms=1000):
    """
    従来の機能との互換性を維持する。
    """

    candidates = get_candidates(
        position,
        movetime_ms=movetime_ms,
        multipv=1
    )

    if not candidates:
        raise RuntimeError("候補手を取得できませんでした")

    return candidates[0]["move"]
