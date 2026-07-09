# DeepFaceLive Install

指导安装、构建与运行第三方开源实时换脸 / 数字人直播工具 [DeepFaceLive](https://github.com/iperov/DeepFaceLive)。

**Upstream Repository**: https://github.com/iperov/DeepFaceLive

## Scope Note

DeepFaceLive 与本仓库（股票智能分析系统）当前主流程无关，不属于 `src/`、`data_provider/`、`api/`、`bot/`、`apps/dsa-web/`、`apps/dsa-desktop/` 的既有职责范围。本 skill 仅提供独立于本仓库业务逻辑的安装 / 运行指引，供未来如需接入"数字人播报"能力时参考；执行本 skill 不应对本仓库既有代码做任何改动，遵循仓库根目录 `AGENTS.md` 的目录边界与最小改动原则。

上游仓库已于 2024-11-13 归档（只读，不再更新），执行前需向用户确认是否接受该风险（无后续安全更新、依赖版本可能过时）。

## Usage

```text
/deepfacelive-install
```

## Instructions

### Step 0: 确认目标环境（必须先问用户，不要假设）

在开始任何下载 / 安装动作前，先向用户确认：

- 目标运行环境：Windows（用预编译包）还是 Linux（需 Docker + NVIDIA 显卡驱动）
- 是否具备 NVIDIA GPU（DeepFaceLive 依赖 GPU 做实时人脸检测 / 换脸推理，纯 CPU 环境基本不可用）
- 是否已安装 Docker（Linux 路径必需）以及 `nvidia-container-toolkit`
- 磁盘空间是否充足（预编译包 + 模型通常数 GB 到十几 GB）
- 使用目的：本地直播 / 视频通话换脸测试，还是训练自定义模型（训练需另外用 [DeepFaceLab](https://github.com/iperov/DeepFaceLab)，不在本 skill 范围内）

若当前执行环境是无 GPU 的沙箱 / CI 容器，明确告知用户：只能生成安装步骤或做到"克隆仓库 + 检查依赖"，无法真正跑通实时换脸推理。

### Step 1（Windows）: 使用官方预编译包

Windows 是官方主推平台，"stand-alone zero-dependency" 免安装包，无需额外装 Python / CUDA，只需显卡驱动：

1. 从官方链接下载对应显卡类型的构建：
   - DirectX12 通用版（NVIDIA / AMD / Intel 均可）
   - NVIDIA 专用版（GTX 1060 6GB+ / RTX 系列，速度更快）
   - 下载入口以仓库 README 中当前有效的 Mega / Yandex 链接为准（原始链接可能失效，需在执行时重新核实）
2. 解压到磁盘根目录（避免路径过长或含中文/空格）
3. 将虚拟内存（分页文件）调整到 32GB 以上
4. 双击运行 `DeepFaceLive.bat` 启动

### Step 2（Linux）: 从源码 / Docker 构建

```bash
git clone https://github.com/iperov/DeepFaceLive.git
cd DeepFaceLive/build/linux/

# 依赖：nvidia-driver-470+，CUDA 11.4+，Docker + nvidia-container-toolkit
# start.sh 会构建镜像并启动容器，随后可参考 example.sh 中的示例参数运行
./start.sh -d /path/to/DeepFaceLive_data -c
```

参数说明：
- `-d <path>`：宿主机上用于存放视频 / 模型等数据的目录，会挂载进容器
- `-c`：将宿主机 `/dev/video*` 等摄像头设备透传进容器

### Step 3: 下载人脸模型

- 官方提供约 30 个预训练换脸模型（`.dfm` 格式，含常见公众人物），下载页面见仓库 README 的模型列表
- 将模型文件放入运行目录下的模型文件夹（Windows 预编译包中路径已固定；Linux 路径以 `-d` 指定的数据目录为准）
- 若需要自定义人脸（如为本项目做"数字人播报"角色），需先用 [DeepFaceLab](https://github.com/iperov/DeepFaceLab) 单独训练 `.dfm` 模型，训练流程不在本 skill 覆盖范围

### Step 4: 运行与配置

启动后（Windows: `DeepFaceLive.bat`；Linux: 容器内 `python main.py`）依次配置：

1. **输入源**：File Source（本地视频文件）或 Camera Source（选择设备与驱动）
2. **Face Detector**：选择检测算法与运行设备（CPU/GPU）
3. **Face Marker**：选择关键点标记模型与设备
4. **Face Swapper**：选择第 3 步准备好的 `.dfm` 模型与运行设备
5. 在 `Final frame` / `Merged frame` 预览窗口确认换脸效果，按需调整各模块参数（如遮罩、颜色迁移强度等）

如需将输出用于直播 / 视频通话（如 OBS、Zoom），参考上游文档：
- 直播场景：`doc/windows/for_streaming.md`
- 视频通话场景：`doc/windows/for_video_calls.md`
- 手机摄像头作为输入：`doc/windows/using_android_phone_camera.md`

### Step 5: 负责任使用提示

DeepFaceLive 属于双用途（dual-use）工具，安装 / 使用前需向用户提示：

- 仅在获得被换脸对象明确同意，或使用自己 / 授权素材的前提下使用
- 不用于伪造他人身份实施欺诈、诽谤、误导性内容传播等用途
- 公开分享合成内容时建议明确标注为 AI 生成 / 换脸内容
- 遵守所在地区关于深度合成内容的法律法规（如中国大陆需遵循《生成式人工智能服务管理暂行办法》及深度合成相关规定，对外提供服务需显著标识）

## Allowed Auto-Actions (No Confirmation Needed)

- 阅读上游仓库文档、README、requirements 文件以核对当前有效步骤
- 在本地生成 / 更新本 skill 文档

## Actions Requiring Confirmation

执行以下动作前，先询问用户：

1. 实际执行 `git clone` 拉取 DeepFaceLive 源码
2. 下载预编译安装包或人脸模型（体积通常数 GB）
3. 构建 / 运行 Docker 镜像
4. 安装系统级依赖（显卡驱动、CUDA、nvidia-container-toolkit 等）
5. 将 DeepFaceLive 相关能力接入本仓库现有产品链路（如报告生成、Web、Desktop、Bot）— 这属于超出本 skill 范围的功能改动，需单独立项确认需求边界
