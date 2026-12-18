# BatonNote

[![Test BatonNote](https://github.com/ryanvii/BatonNote/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ryanvii/BatonNote/actions/workflows/ci.yml) · Python 3.10+ · macOS / Linux · [Beta](CHANGELOG.md) · [MIT](LICENSE)

**从 Claude Code 切到 Codex，不用从头讲项目。** BatonNote 让 Claude Code、Codex 和 Antigravity 在同一台电脑上共用一份本地 Markdown 交接笔记。只写三行，分别记录**已完成、待核对、下一步**。

收工时先审阅草稿。下次开工时，旧会话不能用过时的版本覆盖新进度。分不清某句话是用户的要求还是助手的建议？可以在自己导入的聊天记录里按发言人查原话。

[English](README.md) · [客户端接入](docs/clients.md) · [命令参考](docs/guide.md) · [隐私边界](SECURITY.md)

![一份经过审阅的进度交给新会话，基于旧版本的改写被拦截](docs/handoff.svg)

## 先看演示

安装 Git 和 Python 3.10 或更高版本后，直接从源码运行演示。

```sh
git clone https://github.com/ryanvii/BatonNote.git
cd BatonNote
python3 -m batonnote demo --zh
```

虚构的三个会话里，助手建议公开源码，用户只允许上架商店并要求源码保密。最后一条消息要求先检查安装包。新会话看到的是经过审阅的交接。旧会话尝试覆盖进度时会遇到版本冲突。

演示会创建并清理临时记忆库。它不访问真实 Agent 配置，不需要账号、API Key 或运行时依赖。

## 创建新项目的记忆库

首个测试版面向 macOS 和 Linux。在源码根目录安装，构建依赖可能需要联网。也可以直接安装本地 wheel。

```sh
python3 -m venv "$HOME/.venvs/batonnote"
. "$HOME/.venvs/batonnote/bin/activate"
python -m pip install .
```

进入要开展工作的项目目录，先看预览，再确认创建。记忆文件保存在项目之外的 `~/.batonnote/vaults/`，这一步不改业务代码。

```sh
batonnote setup
batonnote setup --apply
batonnote resume
```

第一次返回 `empty`。保留开工时的 `base` 版本号，下面用它替换 BASE。

```sh
batonnote save --base BASE --done "安装测试已通过" \
  --check "待核对安装包是否包含私有源码" \
  --next "列出包内文件，先不发布" --draft
```

用返回的草稿编号替换 ID。先看差异，确认内容后再执行带 `--apply` 的命令。

```sh
batonnote review @ ID
batonnote review @ ID --apply
batonnote resume
```

其他会话已更新进度时，旧版本会被拒绝。手动核对差异，避免直接换上新版本号重试。超过七天的草稿不能直接生效。超过七天的交接默认隐藏正文，可通过 `resume --include-review` 人工检查。

## 用自然语言交接

确保客户端能从 PATH 找到 `batonnote`。在绑定的项目根目录选择一款客户端，也可将 codex 替换为 claude 或 antigravity。

```sh
batonnote connect codex
batonnote connect codex --apply
```

重载客户端后，可以尝试下面两句话。

> 用 BatonNote 接着昨天的工作，先检查笔记与代码有没有矛盾。

> 用 BatonNote 留一份收工草稿，把检查过的内容和待确认项分开。先让我看，不更新正式进度。

可选的 `--hooks` 只发送固定启动提醒。它不会把旧笔记自动塞进系统提示。安装前可查看涉及的文件，遇到不同的既有配置不会覆盖。[接入与移除](docs/clients.md)

## 存疑时回查原话

```sh
batonnote import @ claude examples/fiction.jsonl
batonnote import @ claude examples/fiction.jsonl --apply
batonnote find @ "付费版" --role user
```

以上样例路径相对于本项目源码目录，在其他工作区中请替换为样例的绝对路径。用 `batonnote show @ REF` 打开完整的已过滤发言。用 `save --ref REF` 可把一条归档引用附在交接上。长期经验用 `lessons` 和 `remember` 单独维护，`history @` 可查旧笔记，`doctor` 可检查本地文件和引用。

时间新不代表事实正确。系统保留发言标签、时间和来源，无法自动判断转述、反讽、真实意图或授权。遇到矛盾先核对。记忆库是本地明文，基础过滤可能漏掉敏感信息。请在导入前审查原文件，勿公开记忆库。程序不会自动上传或同步，客户端读取的内容仍可能传给其模型服务商。

## 项目由来

BatonNote 源于一套跨编程助手维护多个项目的 Markdown 工作流。短索引和独立项目笔记的组织方式参考了 [Agent Memory Repo](https://github.com/AgentMemoryRepo/agentmemoryrepo)。本测试版使用独立的版本格式，创建新的记忆库，保留已有记忆目录。

[更多使用示例](docs/guide.md) · [接入与移除](docs/clients.md) · [参与贡献](CONTRIBUTING.md)
