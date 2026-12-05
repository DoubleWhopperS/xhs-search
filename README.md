# xhs-search

在 Codex 里查找、解读和下载小红书公开笔记。用公开网页搜索获取候选链接，读取正文和媒体数量，按需生成媒体预览或保存原图和视频。

## 能力

| 任务 | 做法 |
| --- | --- |
| 按关键词找笔记 | 用宿主的网页搜索查 RedNote 公开索引，可按子主题或语言发起多组查询 |
| 按链接读正文 | 识别单条分享文案或批量读取笔记链接，按笔记 ID 去重，通过本机 XHS-Downloader 取标题、正文和媒体数量 |
| 解读图文 | 只取选中的配图，生成预览交给 Agent 查看 |
| 解读视频 | 临时取选中的视频，抽取带时间戳的 JPEG 帧，供 Agent 结合笔记正文判断 |
| 下载原始媒体 | 按分享链接或调研结果保存原图和视频到指定目录，图片可按序号选取 |

网页索引受公开收录范围和更新速度影响。站内热度排名、全量搜索和仅登录后可见的笔记在该入口无法保证。一个候选能否解读，以实际读取的正文和媒体为准。视频预览返回画面及音轨是否存在，口播需要另行转录。

## 本机使用

需要 Python 3.9 或更新版本（推荐 3.10+）及单独安装的 XHS-Downloader 2.8。媒体预览还需 FFmpeg，视频抽帧需 ffprobe。将完整的 CLI 安装目录放在 `$HOME/.local/share/xhs-downloader/2.8/`，包含 `XHS-Downloader` 可执行文件及随附库和资源。运行 `downloader-path` 可查看实际路径，其他安装位置在子命令前通过 `--downloader` 指定。已在 macOS Apple Silicon 上实测。[上游发布版](https://github.com/JoeanAmier/XHS-Downloader/releases/tag/2.8)

在仓库根目录安装到 Codex。

~~~sh
xhs_skill_dir="${CODEX_HOME:-$HOME/.codex}/skills/xhs-research"
mkdir -p "$(dirname "$xhs_skill_dir")"
mkdir "$xhs_skill_dir" &&
  cp SKILL.md "$xhs_skill_dir/" &&
  cp -R scripts "$xhs_skill_dir/"
~~~

在 Codex 输入「$xhs-research 帮我查小红书关于台北咖啡和旅行路线的公开笔记，按主题综合，需要时看图」。也可以直接批读已知的公开分享链接，输入文件每行一条链接。

~~~sh
python3 scripts/xhs_research.py downloader-path
python3 scripts/xhs_research.py read "$note_url"
python3 scripts/xhs_research.py read --input "$candidate_file"
python3 scripts/xhs_research.py preview "$note_url" --kind images --index 1 --index 3 --output-dir "$preview_dir"
python3 scripts/xhs_research.py preview "$note_url" --kind video --frames 6 --output-dir "$preview_dir"
~~~

批读时关闭图片和视频下载。预览所需的源文件在临时目录处理并自动清理，预览图保存在指定目录，调用方查看后可清理。已知分享链接可以保留原有分享参数。脚本使用空 Cookie 请求公开笔记，输出不带链接查询参数。搜索使用宿主已有的网页搜索能力，读取和预览无需另配小红书账号或第三方数据 API Key。

下载素材时，可以在 Codex 输入「$xhs-research 把这条链接的第 1、3 张原图保存到我指定的目录」。命令和视频下载设置见 [下载原图或视频](SKILL.md#下载原图或视频)。

## 上游依赖

本仓库的 Skill 和脚本通过 CLI 调用用户单独安装的 XHS-Downloader。上游项目按 GPL-3.0 发布。[XHS-Downloader v2.8 许可证](https://github.com/JoeanAmier/XHS-Downloader/blob/2.8/LICENSE)
