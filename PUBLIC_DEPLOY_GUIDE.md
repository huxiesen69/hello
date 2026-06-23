# 公网使用部署说明

目标：让手机不在同一 Wi-Fi 下，只要有互联网就能随时访问同一份复习数据。

## 推荐方案

推荐把同步服务部署到云端。这样有几个好处：

- 电脑不需要一直开着
- iPhone、Android、Windows 桌面版都能连同一个公网地址
- 数据保存在云端磁盘里，不会因为重启服务而丢失
- 已经支持访问口令，公网开放更安全

这份项目已经补好了公网部署需要的能力：

- 支持环境变量 `SKIN_REVIEW_SYNC_TOKEN` 作为访问口令
- 支持环境变量 `SKIN_REVIEW_WEB_DATA_DIR` 指定云端数据目录
- 网页版可以输入口令后访问
- 桌面版同步设置里可以填写公网地址和口令
- 已提供 `Dockerfile`，适合直接部署到 Railway 这类云平台

## 我推荐你走这条路径

平台：Railway

原因：

- 部署 Python Web 服务比较省事
- 自带 HTTPS 公网地址
- 可以给服务挂载持久化 Volume
- 后续如果要换域名，也容易继续扩展

## 部署前准备

你需要准备：

1. 一个 GitHub 账号
2. 一个 Railway 账号
3. 把当前项目上传到 GitHub 仓库

## 第一步：把项目上传到 GitHub

如果这个项目还没有在 GitHub 上：

1. 在 GitHub 新建一个仓库
2. 把 `C:\Users\xs_29\skin-review-reminder` 这个项目上传上去

如果你已经会用 Git，常见命令是：

```powershell
cd C:\Users\xs_29\skin-review-reminder
git init
git add .
git commit -m "Prepare public deploy"
git branch -M main
git remote add origin <你的 GitHub 仓库地址>
git push -u origin main
```

## 第二步：生成一串访问口令

这串口令会用在：

- 手机网页首次访问时输入
- Windows 桌面版同步设置里填写
- 云端服务的访问保护

可以直接在 PowerShell 里生成：

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

把生成出来的那一串保存好，后面会用到。

## 第三步：在 Railway 创建项目

1. 登录 Railway
2. 选择 `New Project`
3. 选择 `Deploy from GitHub repo`
4. 选中你的仓库

Railway 会读取项目里的 `Dockerfile` 来部署。

## 第四步：给 Railway 服务加持久化存储

这一步很关键，不做的话云端数据会随着重新部署而丢失。

1. 在 Railway 项目里进入你的服务
2. 添加一个 `Volume`
3. 挂载路径填：`/data`

然后在服务环境变量里设置：

```text
SKIN_REVIEW_WEB_DATA_DIR=/data
```

## 第五步：设置访问口令

在 Railway 服务环境变量里再新增：

```text
SKIN_REVIEW_SYNC_TOKEN=你刚才生成的那串口令
```

例如：

```text
SKIN_REVIEW_SYNC_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxx
```

## 第六步：触发部署并拿到公网地址

部署成功后，Railway 会给你一个公网 HTTPS 地址，类似：

```text
https://skin-review-reminder-production.up.railway.app
```

这个地址就是以后所有设备共同访问的地址。

## 第七步：手机端使用

### iPhone / Android

1. 在手机浏览器里打开 Railway 给你的 HTTPS 地址
2. 首次访问时，输入你设置的同步口令
3. 成功后就会进入复习界面
4. 可以把网页添加到主屏幕，当作 App 用

如果你想让第一次更省事，也可以把地址做成：

```text
https://你的公网域名/?token=你的口令
```

首次打开后，网页会自动保存口令，然后把地址栏里的 `token` 参数去掉。

## 第八步：Windows 桌面版接入同一份云端数据

打开桌面版后：

1. 点击 `同步设置`
2. 同步服务地址填写你的 Railway HTTPS 地址
3. 访问口令填写和云端一致的那一串口令
4. 点击 `连接并测试`

连接成功后，桌面版和手机网页版就会共用同一份数据。

## 第九步：验证是否真的实现“异地可用”

建议这样验证：

1. 手机先关闭 Wi-Fi，只用 4G / 5G
2. 打开你的公网地址
3. 在手机上点一个词条“已复习”
4. 再去桌面版刷新，看进度是否同步变化

如果同步正常，就说明已经实现：

- 不在同一 Wi-Fi 也能用
- 只要有互联网就能访问
- 手机和电脑共享同一份复习数据

## 重要提醒

### 1. 不要把口令随便发给别人

因为拿到口令的人就能访问并修改你的复习数据。

### 2. 必须挂载 Volume

如果没有持久化 Volume，重新部署后云端数据可能会重置。

### 3. 尽量只存学习条目，不存患者隐私

这个系统适合管理疾病复习进度，不建议存放任何患者身份信息。

## 如果你不想上云

也可以用内网穿透方案，例如 Cloudflare Tunnel。

但这种方式有两个前提：

- 你的那台电脑必须一直开着
- 同步服务必须一直运行

所以从长期使用角度，我仍然更推荐 Railway 这种云端部署方式。

## 下一步建议

最适合你的推进顺序是：

1. 先把项目推到 GitHub
2. 我再继续带你做 Railway 实际部署
3. 部署成功后，再一起验证手机 4G/5G 和桌面版同步
