# 山海回响 · Unity 工程

本工程使用 Unity 2022.3.62f3（96770f904ca7）和 Built-in Render Pipeline，目标为 Windows Standalone 64-bit。实际组装所用的官方编辑器位于上一级目录 `Process/UnityToolchain/2022.3.62f3/Editor/Unity.exe`。本机原有 2022.3.62f3c1 编辑器启动时提示 Sentinel H0007。地形采用顶点权重混合，植被采用双面 Alpha Cutout Shader。

## 运行

在 Unity Hub 中将本目录作为工程添加并打开，双击 `Assets/Scenes/Shanhai.unity` 然后点击 Play。需要从 FBX 重建时，选择 **Shanhai → Assemble scene**。在缺少该场景的全新工程副本中，空白编辑器会在首次编译和导入后组装场景。Windows 构建成功后的程序位于上一级目录的 `Build/ShanhaiEchoes.exe`，需与同级 `ShanhaiEchoes_Data` 和其余运行文件一起使用。

| 操作 | 按键 |
| --- | --- |
| 移动与转身 | WASD / 方向键，鼠标转向 |
| 加速 / 跳跃 | Shift / Space |
| 点击科普标记 | 将视线对准青色标记，点击左键 |
| 观景点 | 1–8，分别跳至八处观景点 |
| 自动巡游 / 俯瞰 | T / O |
| 鹦鹉螺跟拍 / 壳内神经剖视 | N / X |
| 切换天气 / 展开科普卡 | V / E |
| 释放鼠标与打开菜单 | Escape / 右键 |
| 界面 / 截图 / 演示流程 | F9 / F12 / G |
| 回到起点 | Home |

VR 以 `--vr` 启动，需要可用的 OpenXR 运行时与已连接头显。头显负责转头，左手主摇杆移动，右手主摇杆离散转向，扳机读取标记，右手主按键切换天气。连接头显后再验收追踪、手柄键位和舒适性。

## 构建

`ImportLandscape.ps1` 从 `Blender/Landscape/export` 导入环境、路线、Shader 与贴图。由 Unity 菜单 **Shanhai → Assemble scene and build Windows** 重建场景和 Windows 程序，也可用批处理参数 `-executeMethod LandscapeBuilder.BuildWindows`。编译脚本预检是 `LandscapeBuilder.VerifyScripts`。本机资产与包源码均需保留在工程内。

本地包位于 `Packages/Vendor`，包括 OpenXR 1.13.2、XR Management 4.5.0、XR Core Utils 2.2.3、XR Legacy Input Helpers 2.1.11 与 Input System 1.14.0。

## 验收

- `--smoke <JSON路径>` 执行快速场景、碰撞、卡片、俯瞰、天气与信号检查。
- `--benchmark <JSON路径>` 在 1920×1080、关闭垂直同步的窗口中运行 96 秒代表性路线，写出显卡、实际窗口尺寸、平均 FPS、P95 帧时、最慢帧、帧时不超过 16.7 毫秒的占比、启动与 Unity 分配内存。
- `--capture-demo <帧目录>` 生成 1920×1080、24 fps、96 秒的 PNG 序列。运行过程中请保留窗口。
- `--capture-folder <目录>` 设置 F12 的保存位置，默认输出在程序所在目录的 `Captures` 文件夹。

## 金碧青绿色调与蕨类

场景色调为金碧青绿，全部来自着色器、天空、雾和后期，未改动模型：`Shanhai/TerrainSplat`、`Shanhai/LandscapeSurface`、`Shanhai/FoliageCutout` 与 `Shanhai/GorgeSky` 共用 `ShanhaiFog.cginc` 里的矿物色与金边函数，全局量由 `GorgeAtmosphere` 按天气设置。

蕨类共 74 株，其中 18 株为 Forma 羽状蕨（`CliffFern_056`–`CliffFern_073`，每株 3,520 三角面），由 `Scripts/add_forma_ferns.py` 在主场景中追加并重新导出。

面数口径：Unity 场景内全部渲染网格按三角化计入（LOD0 逐实例），另计远景 LOD 网格与雨滴粒子面片，上限 500,000；当前 LOD0 为 476,550，远景 LOD 13,312，粒子 768，合计 490,630。

修订版按 G 进入演示，第 2 至 5 秒从栈道侧上方跟拍骑手。观景标记的可见尺寸为 0.18 × 0.26 × 0.18 m，射线命中盒为 0.72 × 1.404 × 0.72 m。

最近一次 Windows 播放器交互检查结果为退出码 0。上一级目录的 `Process/MediaReview/smoke.json` 记录了全部 8 个观景点、6 种植物、2 处岩石以及神经剖视、降雨、骑手、鹦鹉螺飞行和五个马赫环的检查。`Process/Nautilus/edge_provenance.json` 保存 3,072 条可见有向连接的源节点、目标节点、带符号权重及端点位置的交叉核验结果。正权与负权分别使用暖色和蓝色，权重绝对值控制光迹亮度和脉冲速度。
