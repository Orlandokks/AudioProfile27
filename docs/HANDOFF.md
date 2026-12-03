# 交接、接收校验与素材来源

本页的传输校验与历史试听路径适用于约 19 GB 的完整交付包。GitHub 版包含素材池、模型及生成器。该版本的安装见 [README](../README.md)，素材完整性可用 `git lfs fsck` 检查。

## 传递哪一个目录

传递包含 `README.md`、`environment.yml`、`pool/`、`runs/`、`studio/`、`tools/`、`config/`、根目录 Python 程序、启动文件和 [handoff_manifest.json](../handoff_manifest.json) 的整个文件夹。它可以位于外接盘、内置硬盘或团队共享盘的本地副本。相对目录层次用于定位素材和配方。

| 交付内容 | 体量或数量 |
|---|---|
| `pool/raw/` 原始录音、分轨及随附来源文件 | 180 份，约 5.56 GB，其中最大的单个源文件约 1.51 GB |
| `pool/prepared/` 统一格式的可剪辑素材 | 887 个 FLAC，约 4.45 GB。部分文件在多个素材角色下编入索引 |
| 两个批次的成品音频 | 368 份 WAV，合计约 8.96 GB，各有一份可重放配方 |
| 网页、生成器、规则、来源清单、声学模型与核验表 | 与数据一同传递。机器专用的 Python 环境由接收方根据根目录的配置安装 |

如果以后制作压缩包，选中项目根目录并保留原有子目录层级。接收方先完整解压，再从该目录启动。复制到普通文件夹或完整解压后即可打开两个 `listen.html` 试听。

## 校验传输

在接收的副本根目录执行以下一项。命令可在 macOS、Windows 或 Linux 上使用。

```console
python tools/verify_handoff.py --quick
python tools/verify_handoff.py
```

第一条按路径和字节数检查，第二条还会对清单中的每个文件计算 SHA-256。工具会列出缺少或损坏的相对路径，并以非零状态退出。用发送方副本补齐相应文件，然后再次校验。接收后新增的批次、上传和本机元数据不影响检查。清单记录交付时的内容，请保留收到的原件。

维护者准备下一版交接时，在已整理的**发送方副本**中运行 `python tools/verify_handoff.py --build`，再运行完整校验。清单对下载、统一素材和成品 WAV 采用来源锁文件、素材索引和渲染配方记录的哈希，对其余文件读取实际内容计算哈希。清单本身单独传递。项目中的 `verify.py` 另用于核对时长、素材组合和采样边界。

## 以后选用 GitHub 或 GitLab

项目根目录附带 [Git LFS 文件规则](../.gitattributes) 与 [本机临时文件忽略规则](../.gitignore)。原始素材、处理后的音轨、成品 WAV 和 ONNX 模型按大文件管理。准备使用仓库时，先确认团队服务的大文件容量、带宽和访问范围，并在首次添加这些文件前安装 Git LFS。依赖和数据传输是两件独立的事。

克隆完整仓库后，在其根目录执行 `git lfs pull`，然后运行上述完整校验。如果校验报告 `Git LFS pointer`，该文件位置仍是文本指针，需取得实际大文件。[GitHub 大文件说明](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-git-large-file-storage) · [GitLab LFS 说明](https://docs.gitlab.com/topics/git/lfs/)

## 来源、署名与公开发布

[原始来源表](../pool/source_credits.csv) 逐条记录作品、作者、来源页、授权说明、下载文件位置与 SHA-256。查某条成品时，先在该批次的 `attribution.csv` 找到它涉及的作品，再查来源表。内部交接时请连同来源表、逐样本署名以及 `pool/raw/` 中的制作方署名文件一起传递。

公开发布前应逐项核对预定用途和署名要求。此库里同时有 CC BY、CC BY-SA、CC0、按原始条目标为公有领域的录音，以及带档案馆权利说明的材料。10 份 JFK 通话记录带 JFK Library 的馆藏权利说明。另有 `lbj_dirksen` 和 `lbj_conference` 两份标为可能受版权限制的 `archive_only` 原件，保存在原始池中。请分别核对节目中另列的音乐署名、原始录音和采用它们的成品。[JFK 电话档案](https://www.jfkpresidentsdesk.org/phone/) · [LBJ 电话档案](https://www.lbjlibrary.org/the-lbj-telephone-tapes)

声学模型随附自己的 [模型说明](../tools/quality_model/README.md) 和 [Apache 2.0 许可证](../tools/quality_model/LICENSE)。生成器源码、模型、每份录音和衍生音频的授权范围应分别确认。

## 运行环境的验证范围

在 Apple Silicon Mac 上，通过交付的 `environment.yml` 新建了 Python 3.11 环境，并在移动到独立目录后执行了启动器自检。实测版本为 NumPy 1.26.4、SoundFile 0.13.1、FFmpeg/ffprobe 8.1.2、ONNX Runtime 1.32.0。模型随项目保存，使用 CPU。在搬迁后的目录中，浏览器实际播放了两份离线试听页，完成现有语音配上传音乐、视频取音、生成和下载。通过命令行重放首批、扩充批次和网页新生成的配方，三份 WAV 都与对应哈希一致。[本次交接验收记录](HANDOFF_CHECKS.json)

Windows x64、Linux x64 与 Intel Mac 已分别检查 Conda 依赖求解及三个 Python 音频／推理包的对应安装文件。原生运行验证在 Apple Silicon Mac 上完成。当前 Apple Silicon 的 ONNX 安装包要求 macOS 14 或以上，Intel Mac 使用另一个兼容安装包。Linux x64 的 Python 音频和推理安装包要求 glibc 2.28 或以上。接收方可用根目录的 `--doctor` 检查本机。[ONNX Runtime 1.32 安装文件](https://pypi.org/project/onnxruntime/1.32.0/#files) · [Intel Mac 兼容版本](https://pypi.org/project/onnxruntime/1.19.2/#files)

## 使用后再交接

网页生成的目标 WAV、JSON 配方、索引和署名位于 `runs/studio_*/`。自己的上传原件及登记信息位于 `pool/uploads/`。上传的常规音轨还会写入 `pool/prepared/<角色>/up_*.flac` 与 `pool/metadata/`，数字静音的 FLAC 位于 `pool/uploads/prepared/`。需要让另一人重放这类配方时，同时带上对应原件、预处理音轨、登记信息和配方。Git 忽略规则默认把日常网页批次与私人上传留在本机，后续交接前请核对要纳入的内容。
