# sub-clean

每 6 小时拉取机场原始 Clash 订阅，保留「剩余流量」「套餐到期」信息节点（到期节点会附加剩余天数，如 `（剩余30天）`，按北京时间计算），删除「官网 / 客服」等广告节点，更新到 Gist。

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
