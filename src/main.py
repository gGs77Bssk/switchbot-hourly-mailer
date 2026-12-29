"""エントリーポイント: SwitchBot から温湿度を取得し Gmail で送信する."""

import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from alert import evaluate, load_active, save_active
from switchbot_client import get_device_status
from humidity import calc_absolute_humidity
from mailer import send_mail
from sheets_logger import log_to_sheet


def main() -> None:
    # --- 環境変数の読み込み ---
    token = os.environ["SWITCHBOT_TOKEN"].strip()
    secret = os.environ["SWITCHBOT_SECRET"].strip()
    device_id = os.environ["SWITCHBOT_DEVICE_ID"].strip()
    gmail_address = os.environ["GMAIL_ADDRESS"].strip()
    gmail_app_password = os.environ["GMAIL_APP_PASSWORD"].strip()
    mail_to = os.environ["MAIL_TO"].strip()
    sheet_webhook = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    state_file = Path(os.environ.get("ALERT_STATE_FILE", ".alert_state/active.json"))
    test_alert = os.environ.get("TEST_ALERT", "").strip().lower() == "true"

    # --- SwitchBot API からデータ取得 ---
    status = get_device_status(token, secret, device_id)
    temperature: float = status["temperature"]
    relative_humidity: float = status["humidity"]
    device_name: str = status.get("deviceName", device_id)

    # --- 絶対湿度の計算 ---
    absolute_humidity = calc_absolute_humidity(temperature, relative_humidity)

    # --- メール組み立て ---
    now = datetime.now(ZoneInfo("Asia/Tokyo"))
    ts = now.strftime("%Y-%m-%d %H:%M")

    subject = f"[室温ログ] {ts} {temperature}℃ / {relative_humidity}%"
    body = (
        f"室温ログ ({ts} JST)\n"
        f"\n"
        f"室温      : {temperature} ℃\n"
        f"相対湿度  : {relative_humidity} %RH\n"
        f"絶対湿度  : {absolute_humidity} g/m³\n"
        f"\n"
        f"デバイス  : {device_name}\n"
    )

    # --- しきい値アラート (記録や定時メールの失敗に巻き込まれないよう先に送る) ---
    messages, active = evaluate(
        relative_humidity, absolute_humidity, load_active(state_file)
    )
    if test_alert:
        messages.append("これはテスト通知です")
    if messages:
        alert_text = "\n".join(messages)
        send_mail(
            gmail_address,
            gmail_app_password,
            mail_to,
            f"【湿度アラート】{' / '.join(messages)}",
            f"{alert_text}\n\n{body}",
        )
        print("Alert mail sent")
    save_active(state_file, active)

    # --- 室温ログは 1 時間に 1 回 (その時間帯の最初の実行だけ) ---
    log_file = state_file.with_name("last_log.txt")
    this_hour = now.strftime("%Y-%m-%d %H")
    if log_file.exists() and log_file.read_text(encoding="utf-8").strip() == this_hour:
        print("Log already sent this hour: alert check only")
        return

    # --- スプレッドシートにログ記録 ---
    if sheet_webhook:
        log_to_sheet(
            sheet_webhook,
            ts,
            temperature,
            relative_humidity,
            absolute_humidity,
            device_name,
        )
        print("Logged to sheet")

    # --- メール送信 ---
    send_mail(gmail_address, gmail_app_password, mail_to, subject, body)
    log_file.write_text(this_hour, encoding="utf-8")
    print(f"Mail sent: {subject}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
