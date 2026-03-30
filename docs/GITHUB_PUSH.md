# 将 SumDown 推送到 GitHub

本地仓库已初始化并完成首次提交（分支 **`main`**）。因当前环境未安装 **GitHub CLI (`gh`)**，需要你在本机执行下列步骤完成远程托管。

## 1. 在 GitHub 上新建仓库

1. 打开 [https://github.com/new](https://github.com/new)  
2. **Repository name** 填写例如 `SumDown`  
3. 选择 **Public** 或 **Private**  
4. **不要**勾选「Add a README / .gitignore / license」（避免与本地首次提交冲突）  
5. 点击 **Create repository**

## 2. 绑定远程并推送

在仓库根目录 `d:\myaiproject\SumDown` 的 PowerShell 中执行（将 `你的用户名` 换成实际 GitHub 用户名）：

```powershell
cd d:\myaiproject\SumDown
git remote add origin https://github.com/hemin-shengsheng/SumDown.git
git push -u origin main
```

若已配置 **SSH**，可改为：

```powershell
git remote add origin git@github.com:你的用户名/SumDown.git
git push -u origin main
```

## 3.（建议）修正提交作者信息

若希望提交记录显示你的真实邮箱，在**本仓库**内执行：

```powershell
git config user.email "3301469182@qq.com"
git config user.name "沈笙"
```

仅影响后续新提交；若要改写已提交的作者，需使用 `git commit --amend` / `rebase`（可选）。

## 4. 可选：使用 GitHub CLI 一键创建并推送

安装 [GitHub CLI](https://cli.github.com/) 并登录后：

```powershell
cd d:\myaiproject\SumDown
gh repo create SumDown --public --source=. --remote=origin --push
```

---

推送完成后，可在仓库简介中附上 README 首段说明，并置顶 **合规与免责** 提醒。
