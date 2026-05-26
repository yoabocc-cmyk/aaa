# 量化回测系统

A股量化选股回测系统，包含数据层、因子引擎、回测引擎和 Streamlit 可视化界面。

## 功能

- **数据层**：通过 akshare (Sina) 拉取全 A 股后复权日线数据，含退市股票（修正幸存者偏差）
- **因子引擎**：22 个量化因子，覆盖动量、成交量、波动率、均线、复合五大类
- **回测引擎**：真实成本模型（佣金+印花税+滑点）、无前视偏差、Walk-Forward 滚动验证
- **可视化**：Streamlit 三页面仪表盘（数据浏览 / 因子回测排名 / 策略详情）

## 快速开始

```bash
pip install -r requirements.txt

# 全量初始化（首次运行，需要数小时）
python init_db.py

# 启动界面
streamlit run ui/app.py

# 每日数据更新（配置到 crontab）
python update.py
```

## 项目结构

```
config.py          全局参数配置
init_db.py         一次性全量初始化脚本
update.py          每日增量更新脚本
data/              数据层（SQLite schema、akshare 拉取、交易日历）
factors/           因子引擎（22 个因子 + 数据加载器）
backtest/          回测引擎（成本模型、指标计算、Walk-Forward）
ui/                Streamlit 可视化界面
```

## 数据说明

- 价格类型：后复权（hfq），避免除权日价格跳空影响因子计算
- 流动性过滤：近 20 日日均成交额 ≥ 1 亿元
- 交易成本：佣金 3bp（最低 5 元）+ 印花税 10bp（仅卖出）+ 滑点 5bp
