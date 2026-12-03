# 数据集说明 · Music / Movie Profile

本文保留完整交付包的逐行规则和历史核验记录。文中引用的两个历史批次在完整交付包中提供。GitHub 版的生成步骤见 [README](README.md)。

原表第 **5–27 行**共 **23 类**。首批每类 6 条，扩充批次每类新增 10 条，编号接续为 `007–016`。播放文件均为 **48 kHz、双声道、16-bit PCM WAV**。

## 声样工作台

按 [项目 README](README.md) 完成首次安装并启动本机网页。选择场景后，可为每个声音位置指定已有素材或上传自己的录音，设置数量及该行参数，再生成、试听并下载 WAV 和可复现的配方。[启动说明](README.md) · [中文使用指南](studio/GUIDE.md) · [HTML 入口](studio/static/index.html)

| 扩充批次 | 文件 |
|---|---|
| 成品和试听 | [离线试听](runs/expansion_05_27/listen.html) · [成品文件夹](runs/expansion_05_27/audio/) · [样本索引](runs/expansion_05_27/index.csv) |
| 素材使用 | [逐行作品数和时间重叠](runs/expansion_05_27/diversity.csv) · [剪辑位置](runs/expansion_05_27/edits.csv) · [逐条来源与署名](runs/expansion_05_27/attribution.csv) |
| 核验 | [成品核验](runs/expansion_05_27/qa.json) · [跨批次核验](runs/expansion_05_27/release_audit.json) · [第 27 行整段声学检查](runs/expansion_05_27/long_scene_acoustics.csv) · [网页验收](studio/qa/browser_check.json) |

扩充批次共 **230 条、8 小时 28 分 31 秒、5,858,141,200 字节 WAV**。两批合计 **368 条、12 小时 57 分 40 秒**。第 5–9 行每行的 10 首新增完整器乐曲均各不相同。第 10、16、17、21 行分别覆盖 10 部电影、10 期播客、10 期访谈和 10 通电话。第 14 行的四次音乐插段合计使用 40 首不同作品。第 18 行覆盖 9 部纪录片，同源录音使用不同时间区段。第 27 行的 10 条各取不同电影来源和不同长音乐。对白、安静前奏和短音效的实际重叠比例详见上表的逐行统计。

公共素材索引有 **909 个条目**，其中 **844 个**可直接在工作台挑选。其余用于保存制作分轨、整段纪录片原声等中间素材。扩充增加了 50 份器乐、18 首带歌声音乐、9 部剧情片的 54 个原声场景，以及 36 段播客、36 段访谈、42 段经筛选的科教片旁白、10 份真实电话录音和 228 个电子音效。衍生的电影对白与无配乐区段可追溯到原片。公开素材的作品、时间位置和授权字段见 [素材索引](pool/asset_index.csv) 与 [原始来源表](pool/source_credits.csv)。

[扩充生成器](generate_more.py) 与网页共用 [素材选择逻辑](studio_library.py)、[原表剪辑规则](recipes.py) 和 [PCM 渲染器](generate.py)。本批种子为 `20261202`，以 `baseline_05_27` 作为去重历史。

## 首批样本

首批种子为 `20261130`。下表及后面的逐行参数记录这 138 条样本的交付情况。

| 入口 | 内容 |
|---|---|
| [离线试听](runs/baseline_05_27/listen.html) | 选择原表行和样本，一键跳至对白、配乐或回切检查点 |
| [成品 WAV](runs/baseline_05_27/audio/) · [样本索引](runs/baseline_05_27/index.csv) | 每类单独目录，索引列出时长、预期 Profile、音频路径与 SHA-256 |
| [素材池](pool/asset_index.csv) · [来源与署名](pool/source_credits.csv) | 可剪辑音轨、录音作者、原始地址、授权字段、原文件位置与摘要 |
| [剪辑时间线](runs/baseline_05_27/edits.csv) · [预期 Profile 时间线](runs/baseline_05_27/expected_profiles.csv) | 音轨在原始素材和成品中的位置、增益、淡变及每个区间允许的输出 |
| [成品核验](runs/baseline_05_27/qa.csv) · [转场声学抽查](runs/baseline_05_27/transition_acoustics.csv) | WAV 实测结果、边界采样对比和分时间窗的声学检测值 |
| [逐样本署名表](runs/baseline_05_27/attribution.csv) · [逐样本配方](runs/baseline_05_27/recipes/) | 将任一 WAV 追溯到具体作品、原始录音和剪辑操作 |

## 首批实测

138 条成品总计 **4 小时 29 分 9.13 秒**，WAV 共 **3,100,639,548 字节**。其中 102 条使用两个或更多剪辑事件或声层，其余 36 条为整曲或连续录音的取样。首批制作时保存了 71 个原始下载条目，59 个进入本批成品。

- 138/138 条通过核验，每类恰好六条。71 个原始下载、292 份无损素材及全部成品均通过 SHA-256 校验。未检出饱和采样，最高采样峰值 −1.50 dBFS。对每个样本抽取的编辑边界和段内窗口，独立重建与成品的最大差值为 0 个 16-bit PCM 最小单位。
- 第 19 行实测语音减音乐电平差依次为 −3、−1.5、0、+1、+2、+3 dB。第 25、26 行的 12 个起播样本在开头 0.73 ms 内均出现超过 −50 dBFS 阈值的采样。起音时间是文件属性。
- 已通过命令行重放完整器乐、等电平语音配乐与最长边界样本，三份重放 WAV 与交付文件逐字节相同。[重放校验](runs/baseline_05_27/replay_check.json)
- [R27_006](runs/baseline_05_27/audio/R27_movie_2m_long_music/R27_006.wav) 总长 9:08。从 0:00 到 2:00 播放无配乐电影，2:00 到 8:00 为连续音乐，8:00 起回到对白，8:30 为回切检查点。完整工程的声学抽查覆盖 96 个 6 秒窗口。[转场抽查记录](runs/baseline_05_27/transition_acoustics.csv)

## 首批逐行实现

具体秒数和电平差是本批采用的实现参数。原图对“长”“短”“接近前景”等描述给出定性要求。原表文字保存在 [scenarios.json](config/scenarios.json)。

| 原表行 | 本批生成方式 | 预期 Profile |
|---|---|---|
| 5 | 六首完整器乐，从原始录音首帧到末帧。检查曲内停顿与语音分数 | Music |
| 6 | 20、25、30、40、50、60 秒安静前奏，交替使用数字静音和低电平室内底噪，再播放完整器乐曲 | Music |
| 7 | 20、25、30、38、45、55 秒自然口语，接完整器乐曲 | Music |
| 8 | 1、2、3、4、6、8 秒安静前奏，接完整器乐曲 | Music |
| 9 | 2、3、4、5、6、8 秒自然口语，接完整器乐曲 | Music |
| 10 | 从电影成片原声截取 55–95 秒连续场景 | Movie 全程 |
| 11 | 电影对白 → 单段 18、27、36、45、54 或 59 秒音乐 → 对白 | Movie 全程 |
| 12 | 相同结构，独立音乐持续 60、72、84、96、108 或 119 秒 | Movie 全程 |
| 13 | 相同结构，独立音乐持续 120、137、155、182、204 或 236 秒，随后有 48–68 秒对白 | 音乐段可切 Music，停止后约 30 秒内回到 Movie |
| 14 | 四组对白和短音乐交替，最后回到对白。每段音乐 5–16 秒 | Movie 全程，避免来回切换 |
| 15 | 在真实电影原声上安排游戏脚步、交互和电子音效，保留电影声层 | Movie，允许少数失败，原表未量化比例 |
| 16 | 播客正文配器乐，语音比音乐高 9–16 dB | Movie |
| 17 | 真实访谈正文配器乐，语音比音乐高 10–16 dB | Movie |
| 18 | 在 ESO 天文馆纪录片的独立旁白轨上配乐，六条来自不同原片位置 | Movie |
| 19 | 语音与音乐同时播放，语音减音乐的目标电平差为 −3、−1.5、0、+1、+2、+3 dB | Movie |
| 20 | 6、8、10、13、16 或 20 秒音乐片头，随后进入播客或访谈正文 | Movie |
| 21 | 裁剪六段不同的真实档案电话通话，保留原有线路音色 | Movie |
| 22 | 从真实播客正文选择语音活跃、音乐检测分数低的连续区段 | Movie |
| 23 | 将游戏音乐与成组脚步、物品交互和电子提示音混合 | Movie |
| 24 | 以游戏和电子音效编排事件，全部声音层均来自音效库 | non-music 调校，通常为 Movie |
| 25 | 从活动音乐位置起播，三条器乐、三条带歌声音乐 | Music |
| 26 | 从演员对白的活动位置直接起播 | Movie |
| 27 | 恰好 120 秒无配乐电影 → 301、310、320、330、345 或 360 秒连续音乐 → 48–68 秒电影对白。六条使用六首不同音乐，每个长音乐段取自同一录音 | 音乐段可切 Music，停止后约 30 秒内回到 Movie |

第 11–14 行同时覆盖器乐和带歌声的音乐。60 秒交界归入第 12 行，120 秒交界归入第 13 行。第 13、27 行允许设备在独立音乐段保持 Movie 或切至 Music。音乐结束后第 30 秒是本批对“约 30 秒”的检查点，文件中保留了之后的实际音频。第 24 行保留原表的 non-music 要求。

## 素材与测量

- 首批建立时，素材池有 **292 份可剪辑的无损音轨**。包括 21 首器乐、12 首带歌声音乐、19 段播客、20 段访谈、8 段档案电话、8 段纪录片独立旁白、10 段自然朗读、113 个电子音效、51 个游戏拟音、6 种长度的数字静音，以及电影原声、对白分轨和底噪等。多个片段可以来自同一节目或电影，作品和录音可用 `raw_ids` 追溯。
- 电影包括《Sintel》《Tears of Steel》《Elephants Dream》《Cosmos Laundromat》。后者两个角色的五条原始声轨有相同的广播时间码，按原片时间轴同步合成对白。另由真实对白与同期环境、拟音生成一条无配乐电影素材。第二个无配乐场景源是《Spring》制作方提供的立体声母带，随附官方片尾署名文件。[Blender 官方分轨](https://studio.blender.org/remixing/)
- 纪录片英语旁白是 Sara Mendes Da Costa 为 ESO 的 *From Earth to the Universe* 所录。下载器从官方分轨包中选取原始旁白 WAV，核对解压字节数和 CRC。播客和访谈来自 10 期 Hacker Public Radio。第 21 行选自 LBJ Library 标明为公有领域的真实电话片段，具有历史电话录音的频带与底噪。[ESO 原片和分轨](https://www.eso.org/public/videos/eso-fettu/) · [HPR 项目](https://hackerpublicradio.org/about.html) · [LBJ 电话档案](https://www.lbjlibrary.org/the-lbj-telephone-tapes)
- 游戏音效使用 Kenney 的 RPG、UI 和数字音效包。音乐来自 Kevin MacLeod、Josh Woodward、Cullah、Kellee Maize 等来源。各原文件的署名和权利字段收录在 [source_credits.csv](pool/source_credits.csv) 中，`archive_only` 表示仅保存在原始档案中。[Kenney](https://kenney.nl/assets/digital-audio) · [Incompetech](https://incompetech.com/music/royalty-free/faq.html)
- 统一音轨以立体声 FLAC 保存，每个索引条目保留原始采样率、声道数和取样时间。单声道来源扩展到双声道。预处理会截取不同节目区段，原始下载文件完整保存在 `pool/raw/`，ESO 文件保留原始旁白成员。剪辑定位以 48 kHz 采样帧为单位，区间采用左闭右开。
- 语音与音乐的电平差在同一组 50 ms 活动语音帧上按 RMS 测量。第 19 行负值表示这些帧中音乐比语音更响。混合后只施加统一增益限制采样峰值至 −1.5 dBFS，保持前景与背景的相对电平。
- YAMNet 对素材的语音、音乐和歌声进行逐时间窗筛查。成品抽查另外读取第 11–13、27 行每条 WAV 的四段 6 秒音频。模型分数用于声学检查，设备应输出的 Profile 由原表定义。[YAMNet 模型说明](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet)

## 按已有配方重放

以下命令均在项目根目录、已激活的 `audio-profile27` 环境中运行。指定一个尚未存在的目标 WAV 文件。重放程序按原配方读取素材、增益和采样范围，并比较输出文件的 SHA-256。

```console
python generate.py --replay runs/baseline_05_27/recipes/R27_001.json --output replay_R27_001.wav
```

日常制作新样本可使用 [生成工作台与命令行说明](studio/GUIDE.md)。新批次请使用单独的运行名，保留已交付的两个批次。

## 从原始素材重建公共索引

接收的项目已经包含可用的素材池和索引。需要维护预处理流程时，在单独的项目副本中依次执行以下命令。中间步骤会重新写入公共索引，最后一步把扩充素材合并回来。已有原件会按锁文件校验，缺失的原件和模型下载需要网络与 `curl`。

```console
python tools/fetch.py
python tools/get_screen_model.py
python prepare.py
python tools/screen.py
python expansion.py
```

来源在 [sources.json](config/sources.json) 中，实际下载字节数与 SHA-256 在 [downloads.lock.json](pool/downloads.lock.json) 中。原批次用 Python 3.10、NumPy 1.26.4、SoundFile 0.13.1 渲染，并在单独环境进行声学筛查。交接时将渲染、编码工具和 ONNX 推理整理进一个 [环境配置](environment.yml)。已有素材可直接在这个环境中生成新样本与重放配方。

[verify.py](verify.py) 回读 WAV，核对声道、时长、峰值、静音、起音、声音层和预期时间线。它会在文件头尾、每段中点和剪辑边界抽取窗口，从源轨重算 PCM 与成品对比。例如，执行 `python verify.py runs/my_row19` 可检查自己生成的批次，并写回批次的 QA 表。对整份交付目录做只读检测时，使用 [传输校验工具](tools/verify_handoff.py)。

不同样本可能使用同一原始作品。划分独立训练集、测试集时可依据原始作品、节目和录音标识控制重叠。设备实际切换 Music 或 Movie 的时刻需通过目标设备播放测量。
