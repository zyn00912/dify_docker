import os
import sys
import base64
import binascii
import hashlib
import argparse
import re
from typing import Tuple

try:
    import psycopg2  # type: ignore
except Exception as e:  # pragma: no cover
    psycopg2 = None


def parse_database_config() -> Tuple[str, str, str, str, int]:
    """
    解析数据库连接参数。

    优先读取环境变量 `DATABASE_URL`（形如：postgresql://user:pass@host:port/dbname），
    如果不存在则读取 `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT`。

    返回值：
    - user: 数据库用户名
    - password: 数据库密码
    - db: 数据库名称
    - host: 数据库主机
    - port: 数据库端口（int）
    """
    db_url = os.getenv("DATABASE_URL")
    if db_url and db_url.startswith("postgres"):
        # 简单解析 postgres URL
        # 允许形如 postgresql://user:pass@host:port/db
        pattern = r"^postgres(?:ql)?://([^:]+):([^@]+)@([^:/]+):?(\d+)?/([^/?#]+)"
        m = re.match(pattern, db_url)
        if m:
            user, password, host, port_str, db = m.groups()
            port = int(port_str) if port_str else 5432
            return user, password, db, host, port

    user = os.getenv("POSTGRES_USER", "postgres")
    password = os.getenv("POSTGRES_PASSWORD", "postgres")
    db = os.getenv("POSTGRES_DB", "dify")
    host = os.getenv("POSTGRES_HOST", "db")
    port = int(os.getenv("POSTGRES_PORT", "5432"))
    return user, password, db, host, port


def hash_password_base64(password: str, salt_base64: str) -> str:
    """
    使用 Dify 的密码存储规则生成密码哈希（Base64）。

    规则说明：
    - 派生密钥：PBKDF2-HMAC-SHA256，迭代 10000 次。
      `dk = hashlib.pbkdf2_hmac('sha256', password_bytes, salt_bytes, 10000)`
    - 存储格式：对 `dk` 做十六进制编码，再对该十六进制字节序列进行 Base64 编码。
      `password = base64.b64encode(binascii.hexlify(dk)).decode()`

    参数：
    - password: 明文密码
    - salt_base64: 账号现有盐的 Base64 字符串（例如 '8CALj3y0GXPq6oWSm+RxTQ=='）

    返回：可直接写入 `accounts.password` 的 Base64 字符串。
    """
    salt = base64.b64decode(salt_base64)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 10000)
    return base64.b64encode(binascii.hexlify(dk)).decode()


def get_account_salt(conn, account_id: str) -> str:
    """
    读取指定账号的 `password_salt`（Base64）。

    参数：
    - conn: psycopg2 的数据库连接对象
    - account_id: 目标账号 ID（UUID 字符串）

    返回：账号的 Base64 盐字符串。

    异常：找不到账号或盐为空时抛出 `RuntimeError`。
    """
    with conn.cursor() as cur:
        cur.execute("SELECT password_salt FROM accounts WHERE id=%s", (account_id,))
        row = cur.fetchone()
        if not row:
            raise RuntimeError("未找到该账号")
        salt_b64 = row[0]
        if not salt_b64:
            raise RuntimeError("该账号的盐为空")
        return salt_b64


def update_account_password(conn, account_id: str, new_password_b64: str) -> None:
    """
    将新的密码哈希（Base64）写回 `accounts.password`。

    参数：
    - conn: psycopg2 的数据库连接对象
    - account_id: 目标账号 ID（UUID 字符串）
    - new_password_b64: 新密码哈希（Base64），由 `hash_password_base64` 生成

    行为：更新并提交事务。
    """
    with conn.cursor() as cur:
        cur.execute("UPDATE accounts SET password=%s WHERE id=%s", (new_password_b64, account_id))
    conn.commit()


def main() -> int:
    """
    命令行入口：为指定账号使用现有盐重置密码。

    使用方式：
    - 干跑（仅计算，不更新数据库）：
      `python scripts/reset_account_password.py --account-id <UUID> --new-password <PLAINTEXT>`

    - 实际更新数据库：
      `python scripts/reset_account_password.py --account-id <UUID> --new-password <PLAINTEXT> --update`

    说明：
    - 建议在 API 容器中执行（容器能通过服务名 `db` 访问 Postgres）。
    - 数据库连接参数来源于 `DATABASE_URL` 或 `POSTGRES_*` 环境变量。
    """
    parser = argparse.ArgumentParser(description="使用现有盐重置指定账号的密码（Dify 算法）")
    parser.add_argument("--account-id", required=True, help="目标账号 ID（UUID）")
    parser.add_argument("--new-password", required=True, help="新的明文密码")
    parser.add_argument("--update", action="store_true", help="写回数据库（默认仅干跑输出）")
    args = parser.parse_args()

    if psycopg2 is None:
        print("错误：容器内未安装 psycopg2，建议在 API 容器执行该脚本。", file=sys.stderr)
        return 2

    user, password, db, host, port = parse_database_config()

    try:
        conn = psycopg2.connect(user=user, password=password, dbname=db, host=host, port=port)
    except Exception as e:
        print(f"连接数据库失败：{e}", file=sys.stderr)
        return 3

    try:
        salt_b64 = get_account_salt(conn, args.account_id)
        new_pw_b64 = hash_password_base64(args.new_password, salt_b64)
        print("账号盐(Base64)：", salt_b64)
        print("新密码哈希(Base64)：", new_pw_b64)
        if args.update:
            update_account_password(conn, args.account_id, new_pw_b64)
            print("数据库已更新。")
        else:
            print("干跑完成：未写回数据库（添加 --update 以执行更新）。")
        return 0
    except Exception as e:
        print(f"执行失败：{e}", file=sys.stderr)
        return 4
    finally:
        try:
            conn.close()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())