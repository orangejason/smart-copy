"""
报警管理器 - 生成并发送报警消息
"""
import datetime
from typing import Dict, List, Optional
from src.config import load_kol_registry

class AlertManager:
    """报警管理器"""
    
    ALERT_LEVELS = {
        "RED": {
            "emoji": "🚨",
            "name": "红色警报",
            "color": "🔴",
            "priority": 1
        },
        "ORANGE": {
            "emoji": "🟠",
            "name": "橙色警报",
            "color": "🟠",
            "priority": 2
        },
        "YELLOW": {
            "emoji": "🟡",
            "name": "黄色预警",
            "color": "🟡",
            "priority": 3
        },
        "INFO": {
            "emoji": "ℹ️",
            "name": "信息",
            "color": "🔵",
            "priority": 4
        },
        "SUCCESS": {
            "emoji": "✅",
            "name": "成功",
            "color": "🟢",
            "priority": 5
        },
        "STOP_LOSS": {
            "emoji": "🛑",
            "name": "止损",
            "color": "🔴",
            "priority": 1
        },
        "TAKE_PROFIT": {
            "emoji": "💰",
            "name": "止盈",
            "color": "🟢",
            "priority": 2
        }
    }
    
    def __init__(self):
        self.kol_registry = load_kol_registry()
        self._kol_name_map = {
            kol["address"].lower(): kol["name"] 
            for kol in self.kol_registry["kol_list"]
        }
        self._style_name_map = {
            style: info["name"]
            for style, info in self.kol_registry["styles"].items()
        }
    
    def _get_kol_name(self, address: str) -> str:
        """获取KOL名称"""
        addr_lower = address.lower()
        if addr_lower in self._kol_name_map:
            return self._kol_name_map[addr_lower]
        
        # 模糊匹配
        for kol_addr, name in self._kol_name_map.items():
            if addr_lower.startswith(kol_addr[:20].lower()):
                return name
        
        return f"{address[:8]}..."
    
    def _get_style_name(self, style: str) -> str:
        """获取风格名称"""
        return self._style_name_map.get(style, style)
    
    def format_signal_alert(self, signal: Dict, consensus_level: str = None) -> str:
        """格式化信号报警"""
        level_info = self.ALERT_LEVELS.get(consensus_level, self.ALERT_LEVELS["INFO"])
        
        sym = signal.get("symbol", "")
        name = signal.get("name", "")
        ca = signal.get("contract", "")
        chain = signal.get("chain", "sol").upper()
        price = signal.get("price", 0)
        mc = signal.get("market_cap", 0)
        chg_24h = signal.get("change_24h", 0) * 100
        holders = signal.get("holder", 0)
        kol_count = signal.get("kol_count", 0)
        kol_styles = signal.get("kol_styles", [])
        total_buy = signal.get("total_buy_sol", 0)
        peak = signal.get("daily_max_change", 0)
        score = signal.get("composite_score", 0)
        
        # 时间
        sig_time = signal.get("latest_signal_time", 0)
        if sig_time:
            time_str = datetime.datetime.fromtimestamp(sig_time).strftime("%H:%M")
        else:
            time_str = "N/A"
        
        # 风格描述
        style_names = [self._get_style_name(s) for s in kol_styles[:3]]
        style_str = " / ".join(style_names) if style_names else "未知"
        
        # Emoji
        emoji = "📈" if chg_24h > 0 else "🔴"
        peak_emoji = "🔥" if peak >= 5 else "⚡" if peak >= 2 else "⬆️"
        
        msg = f"""
{level_info['emoji']} {level_info['name']} - {sym} ({name})

📊 基础数据
├ 代币: {sym}
├ 名称: {name}
├ CA: {ca[:40]}...
├ 链: {chain}
├ 价格: ${price:.8f}
├ 市值: ${mc:,.0f}
├ 24h涨跌: {emoji} {chg_24h:+.1f}%
├ Holders: {holders}
└ 峰值: {peak_emoji} {peak:.2f}x

👥 KOL共识
├ KOL数量: {kol_count} 个
├ 风格: {style_str}
├ 总买入: {total_buy:.1f} SOL
├ 综合评分: {score:.1f}/100
└ 信号时间: {time_str}

🏷️ Top KOL买入者:"""
        
        # Top 3 KOL
        top_kols = signal.get("top_kol_addresses", [])
        for i, kol in enumerate(top_kols[:3], 1):
            kol_name = self._get_kol_name(kol.get("address", ""))
            buy_amt = kol.get("buy_amount", 0)
            orders = kol.get("order_count", 0)
            msg += f"""
   #{i}: {kol_name}
       买入: {buy_amt:.1f} SOL ({orders}笔)"""
        
        msg += f"""

🎯 操作建议:"""
        
        if consensus_level == "RED":
            msg += "\n   ⭐⭐⭐ 强烈建议关注，多KOL共识！"
        elif consensus_level == "ORANGE":
            msg += "\n   ⭐⭐ 建议关注"
        else:
            msg += "\n   ⭐ 观察中"
        
        if score >= 80:
            msg += "\n   🎯 评分优秀 (80+)，可考虑建仓"
        elif score >= 70:
            msg += "\n   ✅ 评分良好 (70+)，可轻仓试探"
        else:
            msg += "\n   ⚠️ 评分一般，先观察"
        
        return msg
    
    def format_stop_loss_alert(self, position: Dict) -> str:
        """格式化止损报警"""
        level = self.ALERT_LEVELS["STOP_LOSS"]
        
        msg = f"""
{level['emoji']} 止损触发 - {position['symbol']} ({position['name']})

📉 止损详情
├ 仓位ID: {position['id']}
├ 入场价: ${position['entry_price']:.8f}
├ 止损价: ${position['stop_loss_price']:.8f}
├ 当前价: ${position['current_price']:.8f}
├ 亏损额: ${position.get('pnl_usd', 0):.2f}
├ 亏损率: {position.get('pnl_pct', 0)*100:.1f}%
├ KOL风格: {position['primary_style']}
└ 平仓原因: {position.get('close_reason', 'N/A')}

💡 总结: {position.get('notes', ['无'])[-1]}
"""
        return msg
    
    def format_take_profit_alert(self, position: Dict) -> str:
        """格式化止盈报警"""
        level = self.ALERT_LEVELS["TAKE_PROFIT"]
        
        msg = f"""
{level['emoji']} 止盈触发 - {position['symbol']} ({position['name']})

💰 止盈详情
├ 仓位ID: {position['id']}
├ 入场价: ${position['entry_price']:.8f}
├ 止盈价: ${position.get('exit_price', 0):.8f}
├ 盈利额: ${position.get('pnl_usd', 0):.2f}
├ 盈利率: {position.get('pnl_pct', 0)*100:.1f}%
├ KOL风格: {position['primary_style']}
└ 平仓原因: {position.get('close_reason', 'N/A')}
"""
        return msg
    
    def format_position_open_alert(self, position: Dict) -> str:
        """格式化新开仓报警"""
        level = self.ALERT_LEVELS["SUCCESS"]
        
        msg = f"""
{level['emoji']} 新开仓位 - {position['symbol']} ({position['name']})

📋 仓位信息
├ 仓位ID: {position['id']}
├ CA: {position['token_ca'][:40]}...
├ 链: {position['chain'].upper()}
├ 入场价: ${position['entry_price']:.8f}
├ 金额: ${position['amount_usd']:.2f}
├ KOL风格: {position['primary_style']}
├ 信号评分: {position['signal_score']:.1f}
├ 止损: {position['stop_loss_pct']*100:.0f}% = ${position['stop_loss_price']:.8f}
├ 止盈1: +{position['take_profit_1_pct']*100:.0f}% = ${position['take_profit_1_price']:.8f}
├ 止盈2: +{position['take_profit_2_pct']*100:.0f}% = ${position['take_profit_2_price']:.8f}
└ 入场时间: {position['entry_time']}
"""
        return msg
    
    def format_daily_report(self, report_data: Dict) -> str:
        """格式化每日报告"""
        date = report_data.get("date", datetime.date.today().isoformat())
        
        msg = f"""
📊 每日跟单报告 - {date}

💰 账户概览
├ 总资金: ${report_data.get('total_capital', 0):,.2f}
├ 总盈亏: ${report_data.get('total_pnl', 0):+.2f}
├ 总盈亏率: {report_data.get('total_pnl_pct', 0):+.2f}%
├ 当日盈亏: ${report_data.get('daily_pnl', 0):+.2f}
├ 当日盈亏率: {report_data.get('daily_pnl_pct', 0):+.2f}%
├ 已投资: ${report_data.get('invested', 0):,.2f}
└ 可用: ${report_data.get('available', 0):,.2f}

📈 交易统计
├ 总交易次数: {report_data.get('total_trades', 0)}
├ 盈利次数: {report_data.get('win_trades', 0)}
├ 亏损次数: {report_data.get('lose_trades', 0)}
├ 胜率: {report_data.get('win_rate', 0)*100:.1f}%
├ 当前持仓: {report_data.get('open_positions', 0)} 个
└ 累计收益率: {report_data.get('total_return_pct', 0):+.2f}%

🏆 最佳交易
├ 代币: {report_data.get('best_trade', {}).get('symbol', 'N/A')}
├ 盈利: ${report_data.get('best_trade', {}).get('pnl', 0):+.2f}
└ 盈利率: {report_data.get('best_trade', {}).get('pnl_pct', 0)*100:+.1f}%

💀 最差交易
├ 代币: {report_data.get('worst_trade', {}).get('symbol', 'N/A')}
├ 亏损: ${report_data.get('worst_trade', {}).get('pnl', 0):+.2f}
└ 亏损率: {report_data.get('worst_trade', {}).get('pnl_pct', 0)*100:+.1f}%

📡 信号统计
├ 收到信号: {report_data.get('signals_received', 0)} 个
├ 共识警报: {report_data.get('consensus_alerts', 0)} 次
├ 红色警报: {report_data.get('red_alerts', 0)} 次
├ 橙色警报: {report_data.get('orange_alerts', 0)} 次
└ 黄色预警: {report_data.get('yellow_alerts', 0)} 次

💡 建议: {report_data.get('suggestion', '继续监控信号，等待机会')}
"""
        return msg

def main():
    """测试报警"""
    am = AlertManager()
    
    print("=== 报警格式测试 ===\n")
    
    # 测试信号报警
    test_signal = {
        "symbol": "MILKA",
        "name": "Milka The Border Collie",
        "contract": "G6q2AMewci42mzM6TjTtjvSJFd4QBCb7hp9ZuYkApump",
        "chain": "sol",
        "price": 0.00000323,
        "market_cap": 3234,
        "change_24h": 0.191,
        "holder": 308,
        "kol_count": 5,
        "kol_styles": ["diamond_hand", "bluechip_player", "whale_player"],
        "total_buy_sol": 495.4,
        "daily_max_change": 18.05,
        "composite_score": 82.5,
        "latest_signal_time": datetime.datetime.now().timestamp(),
        "top_kol_addresses": [
            {"address": "ELmnTc6rb3uVhcfnr9ispNbRAzur6Bj2rL23w4kVZp", "buy_amount": 251.9, "order_count": 2},
            {"address": "54Pz1e35z9uoFdnxtzjp7xZQoFiofqhdayQWBMN7dsuy", "buy_amount": 169.9, "order_count": 3},
            {"address": "BAyokgo3oEvV6F13GXT8kj3DCVBoVrjH3ZiXjKPFpump", "buy_amount": 73.6, "order_count": 1}
        ]
    }
    
    print(am.format_signal_alert(test_signal, "ORANGE"))

if __name__ == "__main__":
    main()
