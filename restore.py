"""离线恢复 LieHead 备份。先停止 run.py，再运行本脚本。"""

import argparse
import socket
from pathlib import Path

from app.database import DATA_DIR
from app.services.backup import BackupError, restore_backup


def main() -> None:
    parser = argparse.ArgumentParser(description="离线恢复 LieHead ZIP 备份；请先停止服务")
    parser.add_argument("backup", type=Path, help="备份 ZIP 文件路径")
    args = parser.parse_args()
    print(f"备份：{args.backup.resolve()}")
    print(f"当前数据：{DATA_DIR}")
    print("请确认 LieHead 服务已经停止。恢复会替换当前数据，旧数据会完整保留在相邻目录。")
    if input("输入 RESTORE 才开始：").strip() != "RESTORE":
        print("已取消，未修改数据。")
        return
    try:
        with socket.create_connection(("127.0.0.1", 8000), timeout=0.5):
            parser.exit(1, "检测到本机 8000 端口仍有服务。请先停止 LieHead，再恢复。\n")
    except OSError:
        pass
    try:
        previous = restore_backup(args.backup, DATA_DIR)
    except BackupError as exc:
        parser.exit(1, f"恢复失败：{exc}\n")
    print(f"恢复完成。旧数据保存在：{previous}")


if __name__ == "__main__":
    main()
