# sub-clean

手动触发的 GitHub Actions 工作流：拉取机场原始 Clash 订阅并更新到 Gist。

- 保留「剩余流量」「套餐到期」信息节点；
- 「剩余流量」改为根据 `subscription-userinfo` 响应头计算的真实用量：`已用 X/Y ░░.. 百分比`（字符进度条）；
- 「套餐到期」附加剩余天数，如 `（剩余30天）`（按北京时间计算）；
- 删除「官网 / 客服」等广告节点；
- 网络失败自动重试 3 次；内容没变化时跳过写入；失败时 Gist 保留上一次成功的内容。

## 手动触发

Actions 页面点 **Run workflow**，或命令行：

```
gh workflow run update-sub.yml -R abzzyyxcpht/sub-clean
```

## 仓库 Secrets

| 名称 | 说明 |
|---|---|
| `ORIGIN_URL` | 机场原始订阅链接 |
| `GIST_ID` | 目标 Gist 的 ID |
| `GIST_TOKEN` | 有 `gist` 权限的 PAT |

## 订阅地址

在客户端中导入 Gist 的 raw 链接：

```
https://gist.githubusercontent.com/<用户名>/<GIST_ID>/raw/clash.yaml
```
