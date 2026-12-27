# 山海回响 · Shanhai Echoes

**基于 VR 的山地自然景观场景构建与沉浸式漫游体验设计**  
虚拟现实技术课程设计作品

![峡谷全景](docs/images/01_峡谷全景.png)

## 项目简介

《山海回响》是一套沿溪谷展开的虚拟漫游场景。场地约 224 m × 224 m，连续栈道串联近岸植被、鹈鹕骑行展项、机械鹦鹉螺和观景区域。项目覆盖建模、UV、PBR 材质、天气、摄像机、读卡交互、自动巡游、Unity 构建与桌面运行验证。

主要技术路线：

- Blender 建模与动画 → FBX/贴图/高度图 → Unity 2022.3.62f3（Built-in Render Pipeline）
- 桌面键鼠与可选 OpenXR 输入路径
- 机械鹦鹉螺飞行跟拍、壳内神经连接组剖视、鹈鹕骑行
- 晴岚/薄雾/细雨天气切换、科普读卡、自动导览
- 几何预算、LOD、植被实例化与运行性能验证

## 仓库内容

| 路径 | 内容 |
|---|---|
| `Unity/` | Unity 工程源码（`Assets`、`Packages`、`ProjectSettings`）；已排除 `Library` 等本机缓存 |
| `Blender/`、`02_blender/` | Blender 源文件、导出物与过程模型 |
| `01_graph/` | 神经连接组图数据 |
| `Textures/`、`Scripts/`、`tools/` | 基础贴图与数据/场景生成脚本 |
| `Process/Nautilus/` | 鹦鹉螺模型、验证数据与第三方许可/署名文件 |
| `Evidence/` | 最终 smoke check 与 1080p 基准测试原始 JSON |
| `docs/images/` | 8 张 1920 × 1080 最终场景截图 |
| `release-assets/` | 本地暂存的构建包、视频、PPT、说明书等大文件；已被 Git 忽略，不上传至 Git 历史 |

Unity 工程说明见 [Unity/README.md](Unity/README.md)。

## 运行

### Windows 构建

从 [Releases](https://github.com/IrisRae/shanhai-echoes/releases/latest) 下载 `ShanhaiEchoes_v1.1.0_Windows.zip`，解压后运行 `ShanhaiEchoes.exe`。请保持 `ShanhaiEchoes_Data`、`UnityPlayer.dll`、`MonoBleedingEdge` 等文件与 EXE 在同一目录。

同一个 Release 还包含：

| 文件 | 内容 |
|---|---|
| `ShanhaiEchoes_DesignReport_v1.1.0.pdf` | 课程设计说明书 |
| `ShanhaiEchoes_Defense_v1.1.0.pptx` | 答辩演示文稿 |
| `ShanhaiEchoes_Walkthrough_96s.mp4` | 96 秒漫游演示 |
| `SHA256SUMS.txt` | 发布文件 SHA-256 校验值 |

常用操作：

| 按键 | 功能 |
|---|---|
| WASD / 方向键、鼠标 | 移动、转向 |
| 左键 / E | 读取、展开或收起科普卡 |
| Shift / 空格 | 加速 / 跳跃 |
| 1–8 / Home | 前往观景点 / 返回入口 |
| T | 开始或结束 78 秒自动导览 |
| O | 切换俯瞰 |
| V | 切换晴岚 / 薄雾 |
| N / X | 鹦鹉螺跟拍 / 神经剖视 |
| G | 96 秒演示流程 |
| F9 / F12 | 隐藏界面 / 截图 |
| Esc 或右键 | 菜单、释放鼠标 |

### 从 Unity 打开

使用 **Unity 2022.3.62f3** 打开 `Unity/`，加载场景 `Assets/Scenes/Shanhai.unity` 后进入 Play。工程使用本地包（位于 `Unity/Packages/Vendor`）和 Built-in Render Pipeline。

### VR

使用 `ShanhaiEchoes.exe --vr` 启动 OpenXR 路径。当前公开记录只验证了 Windows 桌面端；真实头显的追踪、双眼帧率和长期佩戴舒适性仍需在设备上单独验证。

## 验证记录

- `Evidence/smoke-final.json`：8 条路线、8 个可读科普点、78 秒巡游、天气切换、机械鹦鹉螺飞行/剖视、鹈鹕骑行等检查项均通过。
- `Evidence/benchmark-cap.json`：RTX 5060 Laptop GPU，1920 × 1080，关闭垂直同步，测量约 95.02 秒；平均 59.987 fps，P95 帧时约 16.67 ms，98.16% 的帧在 16.7 ms 内；启动到首场景约 3.79 秒。

以上结果适用于当前构建、分辨率和硬件条件，不代表所有设备。

## 已知限制

- 头显端的双眼帧率和长期佩戴舒适性尚未单独量化。
- 天气种类、雨滴与水面交互、自动巡游/人工漫游切换仍可继续完善。
- 壳内神经云展示 6,000 个节点、3,072 条抽样有向边，属于连接组数据的可视化抽样，不是全量计算图。

## 第三方组件与授权

- `Process/Nautilus/` 的上游来源、MIT 许可、AI 生成说明及必需署名见 [CREDITS.md](Process/Nautilus/CREDITS.md) 和 [LICENSE-THIRD-PARTY](Process/Nautilus/LICENSE-THIRD-PARTY)。
- `Unity/Packages/Vendor/` 中的 Unity/OpenXR 等第三方包遵循各自许可，不因本仓库而改变。
- 本项目为课程设计作品；除已列明的第三方许可外，作者未另行声明开放源代码许可证。若要公开复用，请先与课程设计小组成员确认授权范围并补齐相应许可。
