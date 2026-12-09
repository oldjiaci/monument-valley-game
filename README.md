# 穹谷 · Monument Echo（纪念碑谷风格微信扫码小游戏）

面向微信内置浏览器深度优化的五重章节等轴视错觉解谜小游戏：**零外部 CDN 依赖**、单文件极速加载、支持单指触控/拖动机关与 Web Audio 五声音阶音效。

## 5 重手工关卡章节
1. **CHAPTER I · 寂静之门** — 旋转石桥与联动踏板
2. **CHAPTER II · 错视之桥** — 经典 Escher 等轴视角高低错位拼接
3. **CHAPTER III · 潮汐方尖** — 可载人渡水的滑移方尖碑
4. **CHAPTER IV · 镜塔回廊** — 星夜双转轮与月光错视天梯
5. **CHAPTER V · 层积圣殿** — 方尖碑、水下转桥与双开关终章

---

## 3 步发布到 GitHub Pages 并微信扫码游玩

1. 在 GitHub 上新建一个**公开仓库**，推荐仓库名为 `monument-valley-game`（对应默认账号 `cjci`，访问地址为 `https://cjci.github.io/monument-valley-game/`）。
2. 双击目录中的 **`一键推送到GitHub.bat`**（或在终端运行 `git push -u origin main`），按浏览器弹窗完成一次 GitHub 授权登录即可自动触发 GitHub Actions 部署网页。
   - 若在 GitHub 仓库 `Settings -> Pages` 中尚未开启，可将 `Source` 选为 **GitHub Actions**（或 `Deploy from a branch -> main / (root)`）。
3. 部署完成后，直接使用微信扫描 **`微信扫码游玩卡片.png`** 或 **`qr_game_pure.png`** 即可直接游玩！
   - 如果你使用了自定义的仓库名或 GitHub 用户名，双击 **`一键更新二维码.bat`** 并粘贴你的新链接，即可重新生成高清二维码与海报卡片。
