# 开发环境部署规范

## 1 概述

项目的部署由三样东西定义：配置文件（`.env.example`）、部署脚本（`script/*.sh`）、部署指导文档（`DEPLOYMENT.md`），均位于仓库根目录并随代码入库。开发环境与生产环境使用同一套，差异只在配置值。

## 2 配置文件

配置文件为仓库根目录的 `.env.example`，入库；使用时复制为 `.env`，`.env` 不入库。

格式为 `KEY=value`，每行一项，`#` 开头为注释；文件头部以注释说明只填用到的项。

每个配置项上方以注释说明三项：用途、是否必填、缺失时的行为。注释须自足——只读 `.env.example` 即可完成配置，不依赖其他文档。

## 3 部署脚本

部署脚本位于 `script/`，共四个：`setup.sh`、`start.sh`、`stop.sh`、`status.sh`，以 POSIX shell 编写；脚本自行定位仓库根目录，可从任意路径执行。

四个脚本各承担一个动作：`setup.sh` 安装依赖并校验 `.env` 中的必填项；`start.sh` 启动 component 并等待就绪；`stop.sh` 停止已启动的 component；`status.sh` 报告各 component 的运行状态。

就绪指 component 可被使用：监听端口可连通，或健康检查接口返回成功；不以进程存在为准。

`start.sh` 完成时在最后一行输出各 component 的名称与端口，供调用方解析；之前的输出为人读的进度信息。

`stop.sh` 停止 `start.sh` 启动的 component。

`status.sh` 输出各 component 的运行状态，每行一个。

主仓与各 worktree 是不同的仓库，各自可独立运行；`start.sh` 对同一仓库重复执行时拒绝并提示已启动，不重复启动 component。

## 4 部署指导文档

部署指导文档为仓库根目录的 `DEPLOYMENT.md`，入库，面向需要部署本项目的 Agent 与人。

`DEPLOYMENT.md` 按固定章节编写：**前置条件**，列出部署所需的工具及版本；**component 说明**，各 component 的用途；**部署步骤**，从配置到启动的完整操作顺序。
