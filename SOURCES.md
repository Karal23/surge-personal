# Sources

整理日期：2026-12-05。

## 收录上游

- 仓库：[fmz200/wool_scripts](https://github.com/fmz200/wool_scripts)
- 作者：fmz200 / 奶思及上游文件列出的贡献者。
- 核对时：6,098 Stars，未归档，最近推送为 2026-12-03；采用其官方 Surge 分 App 文件。
- 许可：GPL-3.0，完整文本保留于本仓库 `LICENSE`。
- 本次选中模块的维护日期为 2026-11-11。日期及仓库活跃度用于筛选，不作为 App 实测通过的证明。
- 每次同步的精确上游提交、文件路径、SHA-256 和规则数量见 `upstream.lock.json`。

## 筛选和修改

1. 仅选择 `sources.json` 列出的 9 个 App、10 个源文件及规则模式。按模块分组，生成单 App 文件和总入口。
2. 不引入上游 `[General]`、代理组、DNS 设置、证书、任务或脚本。旧的 `loon.103516.xyz` 引用没有进入产物。
3. 淘宝与京东的 JavaScript 头部日期分别为 2024-10-15、2024-04-18；文件历史最后变更为 2025-06-30 的历史重置提交，因此没有因模块头部更新而将这些脚本视为新适配。
4. 小红书脚本最后更新为 2026-06-05，含去水印、下载解锁和界面修改，本版只选其模块中的广告域名和广告接口规则。
5. 去掉购物推荐、导航栏、AI 入口、下载限制等非广告修改；叮咚和闲鱼的外部脚本没有自动转存进仓库。
6. 中国联通从混合表达式中移除 `accountListData`；跳过 `getclientconfig` 和跨域泛化的广告正则，保留明确广告接口。
7. 中国电信去掉旧的固定 IP 拦截和天翼云盘入口。京东未引入 HTTPDNS 地址拦截。
8. MITM 域名按实际选中规则精确列出；美团补齐选中开屏接口需要的 `wmapi.meituan.com`，不继承整份合集的解密范围。

## 调查后未采用的候选

- `fmz200/wool_scripts` 的 `BankOfChina.sgmodule`：只有 MITM 主机名，没有广告拦截内容。
- 同仓库 `TikTok.sgmodule`：名称为“抖音”，仅两条宽泛域名规则，不作为国际版 TikTok 的适配。
- 同仓库 `Twitter.sgmodule`：域名规则不足以证明 App 信息流广告可过滤。
- `laincat/Rules` 的红果规则：核对时 4 Stars，包含共用域名拦截，未满足本次偏好。
- `QingRex/LoonKissSurge`：核对时最近推送为 2026-04-19，未用它填补缺失 App。
- `HotKids/Rules`：近期有更新，但候选是转同步合集，未将重新打包日期当成各 App 已重新适配的依据。

## Surge 文档

- [Modules](https://manual.nssurge.com/profile/module.html)
- [Module updates remain an action in the app](https://manual.nssurge.com/tools/cli.html)
- [Native profile validation service](https://manual.nssurge.com/tools/profile-validation.html)
