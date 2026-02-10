import os
import re
import json
import requests
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


class FeishuNotifier:
    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    def send_message(self, title: str, content: List[List[dict]]) -> bool:
        """发送飞书卡片消息"""
        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {
                        "tag": "plain_text",
                        "content": title
                    },
                    "template": "blue"
                },
                "elements": [
                    {
                        "tag": "div",
                        "fields": content
                    }
                ]
            }
        }

        try:
            response = requests.post(
                self.webhook_url,
                headers={"Content-Type": "application/json"},
                data=json.dumps(payload),
                timeout=10
            )
            return response.status_code == 200
        except Exception as e:
            print(f"发送飞书消息失败: {e}")
            return False

    def notify_training_started(self, log_path: str, total_epochs: int = None):
        """通知训练开始"""
        fields = [
            {"is_short": False, "text": {"tag": "lark_md", "content": f"**日志路径:** {log_path}"}}
        ]
        if total_epochs:
            fields.append({"is_short": True, "text": {"tag": "lark_md", "content": f"**总轮次:** {total_epochs}"}})
        fields.append({"is_short": True, "text": {"tag": "lark_md", "content": f"**开始时间:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"}})

        self.send_message("🚀 Replay 训练已开始", fields)

    def notify_training_progress(self, epoch: int, total_epochs: int, loss: float,
                                  loss_change: str, training_speed: str, progress_pct: int = None):
        """通知训练进度"""
        fields = [
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**当前轮次:** {epoch}/{total_epochs}"}},
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**进度:** {progress_pct}%" if progress_pct else f"**进度:** {epoch}/{total_epochs}"}},
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**当前损失:** {loss:.4f}"}},
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**损失变化:** {loss_change}"}},
            {"is_short": False, "text": {"tag": "lark_md", "content": f"**本轮耗时:** {training_speed}"}}
        ]

        self.send_message(f"📊 训练进度更新 - Epoch {epoch}", fields)

    def notify_training_interrupted(self, epoch: int, total_epochs: int, loss: float,
                                      start_time: str, interrupt_time: str):
        """通知训练被中断（软件关闭）"""
        fields = [
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**中断轮次:** {epoch}/{total_epochs}"}},
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**当前损失:** {loss:.4f}" if loss else "**当前损失:** N/A"}},
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**开始时间:** {start_time}"}},
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**中断时间:** {interrupt_time}"}}
        ]

        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": "⚠️ 训练已中断"},
                    "template": "red"
                },
                "elements": [{"tag": "div", "fields": fields}]
            }
        }

        try:
            requests.post(self.webhook_url, headers={"Content-Type": "application/json"},
                         data=json.dumps(payload), timeout=10)
        except Exception as e:
            print(f"发送飞书消息失败: {e}")

    def notify_training_completed(self, epoch: int, lowest_loss: float, lowest_loss_epoch: int,
                                   status: str, start_time: str, end_time: str):
        """通知训练完成"""
        status_text = "✅ 训练已完成" if status == "completed" else "⏹️ 训练提前停止"
        template = "green" if status == "completed" else "orange"

        fields = [
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**最终轮次:** {epoch}"}},
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**最低损失:** {lowest_loss:.4f}"}},
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**最佳轮次:** Epoch {lowest_loss_epoch}"}},
            {"is_short": True, "text": {"tag": "lark_md", "content": f"**开始时间:** {start_time}"}},
            {"is_short": False, "text": {"tag": "lark_md", "content": f"**结束时间:** {end_time}"}}
        ]

        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": status_text},
                    "template": template
                },
                "elements": [{"tag": "div", "fields": fields}]
            }
        }

        try:
            requests.post(self.webhook_url, headers={"Content-Type": "application/json"},
                         data=json.dumps(payload), timeout=10)
        except Exception as e:
            print(f"发送飞书消息失败: {e}")


class ReplayTrainingMonitor:
    def __init__(self, log_base_path: str = "/Users/gudong/Library/Logs/Replay"):
        self.log_base_path = log_base_path

    def get_latest_log_path(self) -> Optional[str]:
        if not os.path.exists(self.log_base_path):
            return None
        
        dirs = [d for d in os.listdir(self.log_base_path) if os.path.isdir(os.path.join(self.log_base_path, d))]
        if not dirs:
            return None
        
        dirs.sort(reverse=True)
        latest_dir = dirs[0]
        log_path = os.path.join(self.log_base_path, latest_dir, "replay-server.log")
        
        if os.path.exists(log_path):
            return log_path
        return None

    def parse_log_file(self, log_path: str) -> Dict:
        result = {
            "status": "unknown",
            "current_epoch": None,
            "total_epochs": None,
            "current_step": None,
            "training_speed": None,
            "loss_gen_all": None,
            "loss_change": None,
            "progress_percentage": None,
            "current_step_display": None,
            "total_steps_display": None,
            "elapsed_time": None,
            "estimated_remaining_time": None,
            "seconds_per_iteration": None,
            "start_time": None,
            "end_time": None,
            "interrupt_time": None,
            "lowest_loss": None,
            "lowest_loss_epoch": None,
            "training_history": []
        }

        if not os.path.exists(log_path):
            result["status"] = "log_file_not_found"
            return result

        try:
            with open(log_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
        except Exception as e:
            result["status"] = f"error_reading_file: {str(e)}"
            return result

        training_started = False
        training_complete = False
        early_stopped = False
        interrupted = False

        for line in lines:
            timestamp_match = re.match(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3})', line)
            if timestamp_match:
                timestamp_str = timestamp_match.group(1)
                try:
                    timestamp = datetime.strptime(timestamp_str, "%Y-%m-%d %H:%M:%S.%f")
                except:
                    continue
            else:
                continue

            if "Starting training..." in line and not training_started:
                training_started = True
                result["start_time"] = timestamp_str
                result["status"] = "training"

            if "Training complete at epoch" in line:
                training_complete = True
                result["status"] = "completed"
                result["end_time"] = timestamp_str
                epoch_match = re.search(r'Training complete at epoch (\d+)', line)
                if epoch_match:
                    result["current_epoch"] = int(epoch_match.group(1))

            if "Early stopping at epoch" in line:
                early_stopped = True
                result["status"] = "early_stopped"
                result["end_time"] = timestamp_str
                epoch_match = re.search(r'Early stopping at epoch (\d+)', line)
                if epoch_match:
                    result["current_epoch"] = int(epoch_match.group(1))

            # 检测软件被关闭（训练中断）
            if ("Killing parent process" in line or "Received SIGINT" in line) and training_started and not training_complete and not early_stopped:
                interrupted = True
                result["interrupt_time"] = timestamp_str

            if "Returning lowest value:" in line:
                loss_match = re.search(r'Returning lowest value: ([\d.]+) at epoch (\d+)', line)
                if loss_match:
                    result["lowest_loss"] = float(loss_match.group(1))
                    result["lowest_loss_epoch"] = int(loss_match.group(2))

            training_match = re.search(r'Training \| epoch=(\d+) \| step=(\d+) \| training_speed=([0-9:]+) \| loss_gen_all=([\d.]+) \((\w+) ([\d.]+)\)', line)
            if training_match:
                epoch = int(training_match.group(1))
                step = int(training_match.group(2))
                training_speed = training_match.group(3)
                loss = float(training_match.group(4))
                change_direction = training_match.group(5)
                change_amount = float(training_match.group(6))

                result["current_epoch"] = epoch
                result["current_step"] = step
                result["training_speed"] = training_speed
                result["loss_gen_all"] = loss
                result["loss_change"] = f"{change_direction} {change_amount}"

                history_entry = {
                    "timestamp": timestamp_str,
                    "epoch": epoch,
                    "step": step,
                    "training_speed": training_speed,
                    "loss": loss,
                    "change_direction": change_direction,
                    "change_amount": change_amount
                }
                result["training_history"].append(history_entry)

            progress_match = re.search(r'\s*(\d+)%\|.*?\|\s*(\d+)/(\d+)\s+\[([0-9:]+)<([0-9:]+),\s*([\d.]+)s/it\]', line)
            if progress_match:
                result["progress_percentage"] = int(progress_match.group(1))
                result["current_step_display"] = int(progress_match.group(2))
                result["total_steps_display"] = int(progress_match.group(3))
                result["elapsed_time"] = progress_match.group(4)
                result["estimated_remaining_time"] = progress_match.group(5)
                result["seconds_per_iteration"] = float(progress_match.group(6))
                
                if result["total_steps_display"]:
                    result["total_epochs"] = result["total_steps_display"]

        if not training_started:
            result["status"] = "not_started"
        elif interrupted:
            result["status"] = "interrupted"

        return result

    def get_training_info(self) -> Dict:
        log_path = self.get_latest_log_path()
        if not log_path:
            return {
                "status": "no_log_file",
                "message": "No log file found"
            }

        result = self.parse_log_file(log_path)
        result["log_path"] = log_path
        return result

    def format_training_info(self, info: Dict) -> str:
        output = []
        output.append("=" * 60)
        output.append("Replay 训练监控信息")
        output.append("=" * 60)
        output.append(f"日志文件: {info.get('log_path', 'N/A')}")
        output.append(f"训练状态: {self._get_status_text(info.get('status'))}")
        output.append("")

        if info.get("start_time"):
            output.append(f"开始时间: {info['start_time']}")
        if info.get("end_time"):
            output.append(f"结束时间: {info['end_time']}")

        output.append("")
        output.append("-" * 60)
        output.append("训练进度")
        output.append("-" * 60)

        if info.get("current_epoch") is not None:
            output.append(f"当前 Epoch: {info['current_epoch']}")
        if info.get("total_epochs") is not None:
            output.append(f"总 Epoch: {info['total_epochs']}")
        if info.get("current_step") is not None:
            output.append(f"当前 Step: {info['current_step']}")
        if info.get("progress_percentage") is not None:
            output.append(f"进度: {info['progress_percentage']}%")

        output.append("")
        output.append("-" * 60)
        output.append("训练指标")
        output.append("-" * 60)

        if info.get("training_speed"):
            output.append(f"训练速度: {info['training_speed']}")
        if info.get("loss_gen_all") is not None:
            output.append(f"当前损失: {info['loss_gen_all']}")
        if info.get("loss_change"):
            output.append(f"损失变化: {info['loss_change']}")

        if info.get("elapsed_time"):
            output.append(f"已用时间: {info['elapsed_time']}")
        if info.get("estimated_remaining_time"):
            output.append(f"预计剩余时间: {info['estimated_remaining_time']}")
        if info.get("seconds_per_iteration") is not None:
            output.append(f"每次迭代耗时: {info['seconds_per_iteration']:.2f} 秒")

        if info.get("lowest_loss") is not None:
            output.append("")
            output.append("-" * 60)
            output.append("最佳结果")
            output.append("-" * 60)
            output.append(f"最低损失: {info['lowest_loss']} (Epoch {info['lowest_loss_epoch']})")

        output.append("=" * 60)
        return "\n".join(output)

    def _get_status_text(self, status: str) -> str:
        status_map = {
            "training": "训练中",
            "completed": "已完成",
            "early_stopped": "提前停止",
            "interrupted": "已中断",
            "not_started": "未开始",
            "no_log_file": "无日志文件",
            "log_file_not_found": "日志文件未找到",
            "unknown": "未知状态"
        }
        return status_map.get(status, status)


class TrainingWatcher:
    """监控训练进度并发送飞书通知"""

    def __init__(self, webhook_url: str, log_base_path: str = "/Users/gudong/Library/Logs/Replay",
                 check_interval: int = 30):
        self.monitor = ReplayTrainingMonitor(log_base_path)
        self.notifier = FeishuNotifier(webhook_url)
        self.check_interval = check_interval

        # 状态追踪
        self.last_epoch = 0
        self.last_status = None
        self.training_started_notified = False
        self.training_completed_notified = False
        self.training_interrupted_notified = False

    def check_and_notify(self) -> Dict:
        """检查训练状态并发送通知"""
        info = self.monitor.get_training_info()
        current_status = info.get("status")
        current_epoch = info.get("current_epoch", 0) or 0

        # 训练开始通知
        if current_status == "training" and not self.training_started_notified:
            self.notifier.notify_training_started(
                log_path=info.get("log_path", ""),
                total_epochs=info.get("total_epochs")
            )
            self.training_started_notified = True
            self.training_completed_notified = False
            self.training_interrupted_notified = False
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 已发送训练开始通知")

        # 进度更新通知（每 10 个 epoch）
        if current_status == "training" and current_epoch > self.last_epoch:
            self.notifier.notify_training_progress(
                epoch=current_epoch,
                total_epochs=info.get("total_epochs", 0) or 0,
                loss=info.get("loss_gen_all", 0) or 0,
                loss_change=info.get("loss_change", ""),
                training_speed=info.get("training_speed", ""),
                progress_pct=info.get("progress_percentage")
            )
            self.last_epoch = current_epoch
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 已发送进度通知: Epoch {current_epoch}")

        # 训练完成通知
        if current_status in ("completed", "early_stopped") and not self.training_completed_notified:
            self.notifier.notify_training_completed(
                epoch=current_epoch,
                lowest_loss=info.get("lowest_loss", 0) or 0,
                lowest_loss_epoch=info.get("lowest_loss_epoch", 0) or 0,
                status=current_status,
                start_time=info.get("start_time", ""),
                end_time=info.get("end_time", "")
            )
            self.training_completed_notified = True
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 已发送训练完成通知")

        # 训练中断通知
        if current_status == "interrupted" and not self.training_interrupted_notified:
            self.notifier.notify_training_interrupted(
                epoch=current_epoch,
                total_epochs=info.get("total_epochs", 0) or 0,
                loss=info.get("loss_gen_all", 0) or 0,
                start_time=info.get("start_time", ""),
                interrupt_time=info.get("interrupt_time", "")
            )
            self.training_interrupted_notified = True
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 已发送训练中断通知")

        self.last_status = current_status
        return info

    def watch(self):
        """持续监控训练状态"""
        import time

        print("=" * 60)
        print("Replay 训练监控已启动")
        print(f"检查间隔: {self.check_interval} 秒")
        print("=" * 60)

        try:
            while True:
                info = self.check_and_notify()
                status = info.get("status", "unknown")

                # 显示当前状态
                if status == "training":
                    epoch = info.get("current_epoch", 0)
                    total = info.get("total_epochs", "?")
                    loss = info.get("loss_gen_all", "?")
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] 训练中 - Epoch {epoch}/{total}, Loss: {loss}")
                elif status in ("completed", "early_stopped"):
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] 训练已结束 ({status})")
                else:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] 状态: {status}")

                time.sleep(self.check_interval)

        except KeyboardInterrupt:
            print("\n监控已停止")

    def reset(self):
        """重置状态追踪（用于新的训练任务）"""
        self.last_epoch = 0
        self.last_status = None
        self.training_started_notified = False
        self.training_completed_notified = False
        self.training_interrupted_notified = False


# 飞书 Webhook URL（通过环境变量注入，避免明文密钥泄露）
FEISHU_WEBHOOK = os.getenv("FEISHU_WEBHOOK", "").strip()
DEFAULT_LOG_BASE_PATH = os.getenv("REPLAY_LOG_BASE_PATH", "/Users/gudong/Library/Logs/Replay").strip()


def main():
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "watch":
        if not FEISHU_WEBHOOK:
            print("未检测到 FEISHU_WEBHOOK 环境变量，无法发送飞书通知。")
            print("请先设置，例如：")
            print("export FEISHU_WEBHOOK='https://open.feishu.cn/open-apis/bot/v2/hook/your-webhook-id'")
            sys.exit(1)

        # 监控模式
        watcher = TrainingWatcher(FEISHU_WEBHOOK, log_base_path=DEFAULT_LOG_BASE_PATH)
        watcher.watch()
    else:
        # 单次查询模式
        monitor = ReplayTrainingMonitor(log_base_path=DEFAULT_LOG_BASE_PATH)
        info = monitor.get_training_info()
        print(monitor.format_training_info(info))


if __name__ == "__main__":
    main()
