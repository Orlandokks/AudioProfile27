# AudioProfile27 · 声样音频生成工作台

AudioProfile27 将器乐、人声、电影原声、节目、电话录音和音效按规则剪辑或混合，生成用于设备 Music / Movie Profile 测试的音频。项目覆盖原表第 **5–27 行**的 **23 类场景**，输出 **48 kHz、双声道、16-bit PCM WAV**，并为每条成品保存可重放的 JSON 配方、剪辑时间线和素材来源。

网页服务、选材、转码、声学筛查和生成均在本机运行。首次安装依赖和下载素材需要联网。素材到齐后，可以离线使用。场景卡片和输出记录中的 Music / Movie 是预期设备模式。实际切换时刻应通过目标设备播放测量。

## 1. 获取项目和素材

### 从 GitHub 克隆

私有仓库需要所有者授予访问权限。仓库包含生成器、网页、场景配置、原始及预处理素材、素材索引和 YAMNet 模型。素材和模型通过 Git LFS 下载，合计约 **10 GB**。首次克隆后的「样本库」为空，生成后会显示本机批次。

先安装 Git 和 [Git LFS](https://git-lfs.com/)，再在终端执行：

~~~console
git lfs install
git clone https://github.com/Orlandokks/AudioProfile27.git
cd AudioProfile27
git lfs pull
~~~

首次下载与正常工作至少需要约 **20 GB** 可用空间，以容纳素材副本及 Git LFS 缓存。另为上传原件和新成品留出空间。48 kHz 双声道 PCM 每生成 1 小时约增加 **0.69 GB**。如果 FLAC 或 ONNX 文件只有百余字节，先运行 `git lfs pull`，确认实际文件已下载，再做环境自检。

### 已收到完整交付文件夹

约 **19 GB** 的完整交付包另含两个已生成批次。将整个目录复制或解压到有写入权限的磁盘，保留相对目录。只想试听时，可以直接在浏览器打开以下本地页面，无需安装 Python：

- `runs/expansion_05_27/listen.html`，扩充批次 230 条，每类 10 条。
- `runs/baseline_05_27/listen.html`，首批 138 条，每类 6 条。

在试听页选择场景和样本，点击时间标记跳转。第 27 行可试听电影、长音乐和返回对白三个阶段。将 `listen.html` 与同批次的 `audio/` 和 `recipes/` 放在一起。两批共 **368 条**，时长约 **12 小时 57 分 40 秒**。

## 2. 首次安装

推荐使用 [Miniforge](https://conda-forge.org/download/)，已有 Conda 也可使用。Windows 打开 **Miniforge Prompt**。macOS 或 Linux 打开终端。进入能看到本 README 和 [environment.yml](environment.yml) 的目录，执行：

~~~console
conda env create -f environment.yml
conda activate audio-profile27
python -c "from pathlib import Path; Path('runs').mkdir(exist_ok=True)"
python start_studio.py --doctor
~~~

环境会安装 Python 3.11、NumPy、SoundFile、FFmpeg/ffprobe 和 ONNX Runtime。已安装同名环境时，从激活命令开始。自检会读取一份真实的预处理 FLAC，检查 FFmpeg/ffprobe，执行一次 YAMNet CPU 推理，并检查 `pool/`、`studio/` 和 `runs/` 是否可写。各平台的交付验证范围见 [交接说明](docs/HANDOFF.md)。

## 3. 启动工作台

| 系统 | 启动方式 |
|---|---|
| macOS | 双击 [Start Audio Studio.command](Start%20Audio%20Studio.command)。也可在项目目录运行 `sh "Start Audio Studio.command"` |
| Windows | 双击 [Start Audio Studio.cmd](Start%20Audio%20Studio.cmd) |
| Linux 或已激活环境的终端 | 在项目目录运行 `python start_studio.py` |

启动器默认打开浏览器。手动访问时，以终端打印的地址为准，通常是 `http://127.0.0.1:8765/`。端口被其他程序占用时会尝试其他端口。需要自行打开页面时可执行 `python start_studio.py --no-browser`。生成期间保留启动窗口，使用结束后在窗口按 **Ctrl+C**。生成、选材和上传都从这里打开，`studio/static/index.html` 由本机服务提供。

## 4. 生成第一条样本

1. 在「生成工作台」选择 **第 19 行**。这是语音与音乐电平接近的混合场景。
2. 在「素材编排」保留自动选材。想自己挑选时，分别打开语音和配乐位置的「选择素材」，按作品、节目、作者或素材编号搜索，先试听，再点「应用选择」。勾选多份时，生成器会在所选素材之间轮换。
3. 将「样本数量」设为 **1**，电平差先选 **0 dB**，随机种子可留空。然后点击「生成音频样本」。电平差是活动语音帧上语音减音乐的电平，正值表示语音更响。
4. 等待页面显示核验完成，点击「在样本库中查看」。试听成品、点选剪辑位置，检查实际电平差和来源，需要时下载 WAV 与 JSON 配方。新批次保存在 `runs/studio_<日期>_<时间>_<编号>/`。
5. 一次可以生成 **1–24 条**。有前奏时长、独立音乐时长或电平差选项的场景可使用「按样本轮换」，也可为全批指定一个参数。第 27 行需要 **120 秒连续无配乐电影素材**和一段 **301–360 秒的连续器乐**，随后接回对白。

完整场景要求见 [场景配置](config/scenarios.json) 和 [数据集逐行说明](DATASET.md)，选材规则和更多示例见 [工作台使用指南](studio/GUIDE.md)。

### 换成自己的录音

1. 在需要替换的位置点「选择素材」→「上传素材」，选准确的声音类型。需要署名时，先填写作者或录音者和授权说明，再选择或拖入文件。
2. 支持 WAV、FLAC、MP3、M4A、AAC、OGG、Opus 和 AIFF。也可从含音轨的 MP4、MOV、MKV 或 WebM 提取第一条音轨。每个文件最多 **1 GiB、120 分钟**。
3. 等待导入完成，点击「应用选择」，再生成样本。如需恢复自动选材，可清空该位置的选择。上传会保存原件并转成 48 kHz 双声道，对适用的素材类型运行本机声学筛查。手动标记的电影对白或无配乐素材请先试听。

上传原件和登记记录存放在 `pool/uploads/`。需要在另一台电脑重放使用自有素材的配方时，应一并传递对应的预处理音轨及登记记录，具体路径见 [交接说明](docs/HANDOFF.md)。

## 5. 命令行生成、检查与重放

在项目根目录激活 `audio-profile27`。以下示例从第 19 行生成两条，使用独立批次名 `my_row19`，并在渲染后做音频核验。单独写 `--history` 表示从空历史开始，适用于首次克隆。

~~~console
conda activate audio-profile27
python generate_more.py --rows 19 --count 2 --first 1 --seed 20261203 --history --run my_row19 --check
python generate.py --replay runs/my_row19/recipes/R19_001.json --output runs/replay_R19_001.wav
~~~

- `--rows 5-27` 可生成所有场景，也支持 `--rows 11-14,19,27`。`--count` 是每行的生成数量，`--first` 是编号起点，`--seed` 控制随机选择。改变参数时请使用新的 `--run` 名称。
- 已有历史批次时，可用 `--history my_row19` 或列出多个批次名，让生成器优先补充不同作品和取样位置。完整交付包中的两个历史批次可用 `--history baseline_05_27 expansion_05_27` 指定。
- 也可单独运行 `python verify.py runs/my_row19`，核对输出格式、时长、采样边界、静音或场景相关指标，并在该批次中写入 QA 文件。
- 精确复现使用 JSON 配方和它引用的预处理素材。重放时指定尚未存在的 WAV 路径，成功会显示 `Identical WAV SHA-256`。相同随机种子下，自动选材还受可用素材和历史批次影响。

## 6. 文件和结果在哪里

| 路径 | 用途 |
|---|---|
| `runs/<批次>/audio/`、`recipes/`、`listen.html` | WAV 成品、逐条配方和可离线打开的试听页。运行后在本机生成 |
| `runs/<批次>/index.csv`、`edits.csv`、`expected_profiles.csv` | 样本位置、时长、剪辑点、增益和预期设备模式时间线 |
| `runs/<批次>/attribution.csv`、`diversity.csv`、`qa.csv` | 逐样本来源署名、扩充生成器的素材复用统计、核验结果 |
| `pool/raw/`、`pool/prepared/` | 180 份原件及随附来源文件，887 份预处理 FLAC |
| [素材索引](pool/asset_index.csv)、[来源与授权](pool/source_credits.csv)、`pool/metadata/` | 909 条索引，其中 844 条可在网页中选用，以及作品、原件哈希、素材电平和声学筛查记录 |
| [场景配置](config/scenarios.json)、[逐行说明](DATASET.md) | 原表要求、示例参数、实验用检查点和历史批次说明 |
| [网页](studio/static/index.html)、[本机服务](studio_server.py)、[批量生成](generate_more.py)、[渲染与重放](generate.py) | 工作台、自动选材、规则渲染和复现入口 |
| [模型说明](tools/quality_model/README.md)、[交接说明](docs/HANDOFF.md) | YAMNet 来源和许可、平台验证范围、交付校验流程 |

如果收到的是附带 `handoff_manifest.json` 的完整交付包，在根目录执行 `python tools/verify_handoff.py --quick` 检查文件齐全和大小。去掉 `--quick` 可逐文件校验 SHA-256。看到 `PASS` 和 `0 errors` 表示通过。GitHub 克隆使用 Git LFS 下载素材，`git lfs fsck` 可检查当前版本的大文件。

## 7. 常见问题

| 现象 | 处理 |
|---|---|
| 找不到 Python 库、FFmpeg 或模型 | 激活 `audio-profile27` 并运行 `python start_studio.py --doctor`。GitHub 克隆可先运行 `git lfs pull` |
| 打开页面后没有参考试听或样本 | GitHub 克隆还没有本机批次时，先按第 4 节生成一条。完整交付包可直接打开两个 `listen.html` |
| 命令行提示找不到 `baseline_05_27` | 首次从空历史生成时显式传 `--history`，或指定当前确实存在的批次 |
| 提示素材类型不合适或时长不足 | 在对应位置换为符合场景的录音，或恢复自动选材。长音乐需要一份连续素材 |
| 浏览器打开了另一份项目或页面无法连接 | 从要操作的目录启动，以终端当前打印的地址为准 |
| 生成时提示无法写入 WAV | 检查目录写权限和可用空间，重新运行自检 |

公开分发音频或其衍生成品前，按 [来源与授权](pool/source_credits.csv) 和 [交接说明](docs/HANDOFF.md) 核对作品许可。模型许可随 [模型文件说明](tools/quality_model/README.md) 附带。
