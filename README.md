# 每日视野 / Daily Brief

响应式个人新闻门户，每日 08:15（UTC+8）自动更新，最多 35 条、优先最近 48 小时新闻，以及国际现货黄金人民币/克参考价。

## 部署
1. Settings → Pages → Source 选择 GitHub Actions。
2. Actions → Daily news site → Run workflow。检查 build、deploy 成功后访问部署输出的网址。
3. 如果工作流无法提交快照，检查本仓库 Actions 写权限。

本地：`python -m unittest discover -s tests -v`，`python scripts/update.py --build-only`；联网更新：`python scripts/update.py`。

免费版使用规则排序，英文来源可能保留英文标题；自动聚合不是独立事实核查。黄金为国际现货人民币/克参考价，不是金饰价格；接口失败时显示旧价或缺失提示。网站公开，请勿提交密钥或私人资料。GitHub 定时执行可能延迟。
