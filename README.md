# 每日视野 / Daily Brief

响应式个人新闻门户，每天早上（UTC+8）自动更新，最多 35 条、优先最近 48 小时新闻，以及国际现货黄金人民币/克参考价。

## 部署
1. Settings → Pages → Source 选择 GitHub Actions。
2. Actions → Daily news site → Run workflow。检查 build、deploy 成功后访问部署输出的网址。
3. 如果工作流无法提交快照，检查本仓库 Actions 写权限。

本地：`python -m unittest discover -s tests -v`，`python scripts/update.py --build-only`；联网更新：`python scripts/update.py`。

免费版使用规则排序，英文来源可能保留英文标题；自动聚合不是独立事实核查。黄金为国际现货人民币/克参考价，不是金饰价格；接口失败时显示旧价或缺失提示。网站公开，请勿提交密钥或私人资料。

## 每日发布与日志

Codex Cloud 每天台北时间 08:00 开始收集加拿大折扣，提交并回读核对后立即派发 `main` 上的 `daily.yml`，传入 `external_scheduler=true`。当日已有覆盖最新折扣补充的合格发布时，工作流会跳过重复构建和部署。部署后工作流会从公开网站读取首页和数据文件，并与本次构建快照逐字节比对。

Codex Cloud 将每日运行结果写入 `logs/runs/YYYY-MM-DD.md`。出现异常时，在 `logs/maintenance/YYYY-MM-DD.md` 记录故障、处理和复核结果。日志文件日期使用台北时间。
