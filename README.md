# Dify Docker

本仓库为 Dify 的 Docker 部署与本地运行示例集合，包含 docker-compose 配置、插件守护进程、nginx 配置、示例插件和数据卷模板。

本 README 提供从本地快速启动、重要配置项说明、常见问题与安全提示（请务必在生产环境移除或替换示例密钥）。

## 主要内容
- `docker-compose.yaml`：服务编排文件（API、db、redis、weaviate、nginx 等）。
- `volumes/`：本地数据卷目录（注意：此目录通常包含运行时数据，不应提交到仓库）。
- `plugin_daemon/`：插件守护相关资源与示例插件包。
- `nginx/`：nginx 配置与入口脚本。
- `file_video_worker/`：示例 worker 服务代码与 Dockerfile。

## 快速开始（开发 / 本地）

下面的指令假设你在 Windows PowerShell 下并已安装 Docker Desktop（含 docker-compose）。

1. 复制示例环境文件并编辑本地密钥（不要将真实密钥提交到仓库）：

```powershell
cp .env.example .env
# 编辑 .env，填写数据库、S3、OPENAI 等运行时必要的真实值（仅本地或在 CI 中注入）
```

2. 启动服务：

```powershell
docker compose up -d
```

3. 查看日志：

```powershell
docker compose logs -f api
```

4. 停止并清理（如果需要）：

```powershell
docker compose down --volumes --remove-orphans
```

## 常见配置简介

- SECRET_KEY: 应为强随机字符串，切勿将真实 SECRET_KEY 提交到仓库。仓库中的 `.env.example` 为占位符 `REPLACE_WITH_YOUR_SECRET`。
- DB / REDIS 密码：请在 `.env` 中为生产环境设置强密码，并在 CI/部署时通过受管密钥注入。
- volumes/: 本地包含数据库和大型 runtime 数据，已在 `.gitignore` 中被忽略，避免将数据卷提交到 git。

## 开发流程建议

- 在本地开发时，保持 `.env` 在本地未被版本控制（已在 `.gitignore` 忽略）。
- 若需要把更改发布到远程仓库：
  1. 在本地确认没有包含 secrets 的提交。
  2. 提交改动：

```powershell
git add .
git commit -m "docs: update README or other changes"
git push origin main
```

## 我们已做的安全操作（在本仓库）
- 仓库中 `.env.example` 的真实 SECRET_KEY 已被替换为占位符。请在本地 `.env` 中使用你自己的密钥。
- 已添加 `.gitignore` 来忽略运行时数据卷和常见临时文件。

## 如果你需要把仓库完整历史中的敏感信息移除
这类操作会改写历史并影响其他协作者。常用工具：`git filter-repo` 或 BFG。操作前请务必备份远程分支（例如创建 `main-backup`）。

## 贡献与许可证
欢迎提交 issue 或 pull request。请在 PR 中说明变更原因与影响范围。

---

如果你需要我把这份 README 提交并推送到远程，我可以现在提交并推送（我会在推送前确认不会把敏感信息带入）。
