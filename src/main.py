"""
Smart Copy Trading Bot - 主程序
监控KOL信号，生成报警，管理仓位
"""
import json
import time
import logging
import datetime
import os
from pathlib import Path

# 设置路径
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.signal_collector import collect_all_signals, collect_multi_agent_signals
from src.scoring_engine import SignalScorer
from src.position_manager import PositionManager
from src.alert_manager import AlertManager
from src.report_generator import ReportGenerator
from src.config import LOGS_DIR, load_portfolio

# 确保日志目录存在
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# 配置日志
log_file = LOGS_DIR / f"smart_copy_{datetime.date.today().isoformat()}.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class SmartCopyBot:
    """智能跟单机器人"""
    
    def __init__(self):
        self.chains = ["sol", "bnb", "eth"]
        self.portfolio = load_portfolio()
        self.scoring_interval = 60  # 每60秒评分一次
        self.position_check_interval = 30  # 每30秒检查仓位
        self.last_score_time = 0
        self.last_position_check = 0
        self.last_report_time = 0
        
        # 核心组件
        self.scorer = SignalScorer()
        self.position_manager = PositionManager()
        self.alert_manager = AlertManager()
        self.report_generator = ReportGenerator()
        
        # 状态
        self.running = False
        self.signals_cache = {"multi_agent": [], "alpha_signals": [], "launchpad": []}
        self.scored_signals = []
        self.alerted_tokens = set()  # 已报警的代币，避免重复报警
        
        logger.info("=" * 60)
        logger.info("Smart Copy Trading Bot 初始化完成")
        logger.info(f"总资金: ${self.portfolio['total_capital_usd']:,.2f}")
        logger.info(f"监控链: {', '.join(self.chains)}")
        logger.info("=" * 60)
    
    def collect_signals(self) -> dict:
        """收集所有信号"""
        logger.info("开始收集信号...")
        
        all_signals = {
            "multi_agent": [],
            "alpha_signals": [],
            "launchpad": [],
            "timestamp": datetime.datetime.now().isoformat()
        }
        
        for chain in self.chains:
            try:
                # Multi-Agent Signals
                ma = collect_multi_agent_signals(chain, limit=100)
                all_signals["multi_agent"].extend(ma)
                logger.info(f"  {chain.upper()}: 收集 {len(ma)} 个 Multi-Agent 信号")
            except Exception as e:
                logger.error(f"  {chain.upper()} Multi-Agent 收集失败: {e}")
            
            try:
                # Alpha Signals
                if chain == "sol":  # Alpha signals 主要关注 Solana
                    from src.signal_collector import collect_alpha_signals
                    alpha = collect_alpha_signals(chain, limit=100)
                    all_signals["alpha_signals"].extend(alpha)
                    logger.info(f"  {chain.upper()}: 收集 {len(alpha)} 个 Alpha 信号")
            except Exception as e:
                logger.error(f"  {chain.upper()} Alpha Signals 收集失败: {e}")
        
        self.signals_cache = all_signals
        return all_signals
    
    def score_and_analyze(self, signals: dict) -> list:
        """评分和分析信号"""
        logger.info("开始评分信号...")
        
        all_signals = signals.get("multi_agent", []) + signals.get("alpha_signals", [])
        
        if not all_signals:
            logger.warning("没有收集到信号")
            return []
        
        # 检测共识
        consensus = self.scorer.detect_consensus(all_signals)
        
        # 评分排序
        scored = self.scorer.rank_signals(all_signals, min_score=0)
        
        # 过滤
        filtered = self.scorer.filter_signals(scored, min_score=60)
        
        logger.info(f"评分完成: {len(scored)} 个信号, {len(filtered)} 个通过筛选")
        
        # 处理共识报警
        for ca, info in consensus.items():
            if ca not in self.alerted_tokens:
                # 找到对应的信号
                for sig in scored:
                    if sig.get("contract") == ca:
                        self._handle_consensus_alert(sig, info)
                        self.alerted_tokens.add(ca)
                        break
        
        return scored
    
    def _handle_consensus_alert(self, signal: dict, consensus_info: dict):
        """处理共识报警"""
        level = consensus_info["level"]
        
        logger.info(f"🚨 共识报警: {signal.get('symbol')} - {level}级 ({consensus_info['total_kols']}个KOL)")
        
        # 这里可以扩展为发送 Telegram 报警
        # alert_msg = self.alert_manager.format_signal_alert(signal, level)
        # send_telegram(alert_msg)
    
    def check_positions(self):
        """检查所有持仓的状态"""
        open_pos = self.position_manager.get_open_positions()
        
        if not open_pos:
            return
        
        for pos in open_pos:
            ca = pos["token_ca"]
            chain = pos["chain"]
            
            try:
                # 获取最新价格
                from src.signal_collector import run_api_command
                result = run_api_command("token-price", chain=chain, contract=ca)
                
                if result.get("data"):
                    price_data = result["data"]
                    if isinstance(price_data, dict):
                        current_price = float(price_data.get("price", 0))
                    else:
                        current_price = float(price_data)
                    
                    if current_price > 0:
                        # 更新价格
                        self.position_manager.update_position_price(ca, current_price)
                        
                        # 检查止损
                        sl_triggered = self.position_manager.check_stop_loss(ca, current_price)
                        if sl_triggered:
                            logger.warning(f"🛑 止损触发: {pos['symbol']}, 亏损 ${sl_triggered.get('pnl_usd', 0):.2f}")
                            # alert_msg = self.alert_manager.format_stop_loss_alert(sl_triggered)
                            # send_telegram(alert_msg)
                        
                        # 检查止盈
                        tp_triggered = self.position_manager.check_take_profit(ca, current_price)
                        if tp_triggered:
                            logger.info(f"💰 止盈触发: {pos['symbol']}, 盈利 ${tp_triggered.get('pnl_usd', 0):.2f}")
                            # alert_msg = self.alert_manager.format_take_profit_alert(tp_triggered)
                            # send_telegram(alert_msg)
            
            except Exception as e:
                logger.error(f"检查持仓 {pos['symbol']} 价格失败: {e}")
    
    def generate_daily_report(self):
        """生成每日报告"""
        try:
            logger.info("生成每日报告...")
            report = self.report_generator.generate_daily_report(save=True)
            
            summary = self.report_generator.get_open_positions_report()
            
            logger.info(f"=== 每日报告 {report.get('date')} ===")
            logger.info(f"总盈亏: ${report.get('total_pnl', 0):+.2f}")
            logger.info(f"胜率: {report.get('win_rate', 0)*100:.1f}%")
            logger.info(f"当前持仓: {report.get('open_positions', 0)} 个")
            logger.info(f"建议: {report.get('suggestion', '')}")
            
            return report
        except Exception as e:
            logger.error(f"生成每日报告失败: {e}")
            return None
    
    def print_top_signals(self, scored_signals: list, top_n: int = 10):
        """打印Top信号"""
        if not scored_signals:
            return
        
        print("\n" + "=" * 80)
        print(f"📊 TOP {top_n} 信号排行")
        print("=" * 80)
        
        now = datetime.datetime.now()
        
        for i, sig in enumerate(scored_signals[:top_n], 1):
            sym = sig.get("symbol", "")[:15]
            score = sig.get("composite_score", 0)
            chg = sig.get("change_24h", 0) * 100
            kols = sig.get("kol_count", 0)
            peak = sig.get("daily_max_change", 0)
            mc = sig.get("market_cap", 0)
            holders = sig.get("holder", 0)
            
            # 信号时间
            sig_time = sig.get("latest_signal_time", 0)
            if sig_time:
                age_min = (now.timestamp() - sig_time) / 60
                time_str = f"{age_min:.0f}分钟前" if age_min < 60 else f"{age_min/60:.1f}小时前"
            else:
                time_str = "N/A"
            
            # Emoji
            chg_emoji = "📈" if chg > 0 else "📉"
            peak_emoji = "🔥" if peak >= 5 else "⚡" if peak >= 2 else "  "
            score_bar = "█" * int(score / 10) + "░" * (10 - int(score / 10))
            
            category = sig.get("category", "unknown")
            cat_emoji = {"meme": "🎯", "bluechip": "💎", "alpha": "🔍"}.get(category, "❓")
            
            print(f"{i:2}. {cat_emoji} {sym:<15} {score_bar} {score:5.1f} | {chg_emoji}{chg:+6.1f}% | KOL:{kols:2d} | {peak_emoji}{peak:.1f}x | MC:${mc:>8,.0f} | 👥{holders:>4d} | {time_str}")
        
        print("=" * 80)
    
    def run_once(self):
        """执行一次循环"""
        # 1. 收集信号
        signals = self.collect_signals()
        
        # 2. 评分和分析
        scored = self.score_and_analyze(signals)
        self.scored_signals = scored
        
        # 3. 打印Top信号
        self.print_top_signals(scored[:15])
        
        # 4. 检查仓位
        self.check_positions()
        
        # 5. 每日报告（每天9点）
        now = datetime.datetime.now()
        if now.hour == 9 and now.minute < 5 and self.last_report_time < now.timestamp() - 3600:
            self.generate_daily_report()
            self.last_report_time = now.timestamp()
    
    def run(self, interval: int = 120):
        """持续运行"""
        self.running = True
        logger.info(f"开始运行，扫描间隔 {interval} 秒")
        
        print("\n" + "🏁 " + "=" * 60)
        print("Smart Copy Trading Bot 启动中...")
        print("按 Ctrl+C 停止")
        print("=" * 60 + "\n")
        
        try:
            while self.running:
                try:
                    self.run_once()
                    
                    # 等待下次扫描
                    for _ in range(interval):
                        if not self.running:
                            break
                        time.sleep(1)
                        
                except KeyboardInterrupt:
                    logger.info("收到停止信号")
                    break
                except Exception as e:
                    logger.error(f"运行出错: {e}")
                    time.sleep(10)  # 出错后等待10秒再重试
                    
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()
    
    def stop(self):
        """停止机器人"""
        self.running = False
        logger.info("Bot 已停止")
        print("\n👋 Bot 已停止运行")


def main():
    """主入口"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Smart Copy Trading Bot")
    parser.add_argument("--interval", "-i", type=int, default=120, help="扫描间隔（秒）")
    parser.add_argument("--once", action="store_true", help="只运行一次")
    parser.add_argument("--report", action="store_true", help="生成每日报告")
    parser.add_argument("--test", action="store_true", help="测试模式")
    
    args = parser.parse_args()
    
    bot = SmartCopyBot()
    
    if args.report:
        bot.generate_daily_report()
    elif args.once:
        bot.run_once()
    elif args.test:
        # 测试模式
        logger.info("测试模式 - 收集并评分信号")
        signals = bot.collect_signals()
        scored = bot.score_and_analyze(signals)
        bot.print_top_signals(scored[:15])
    else:
        bot.run(interval=args.interval)


if __name__ == "__main__":
    main()
