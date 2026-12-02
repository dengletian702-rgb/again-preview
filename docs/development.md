# Purupurugo 开发指南

## 从空目录跑起来

在克隆好的仓库根目录执行以下命令。示例适用于 macOS 或 Linux，已用 Python 3.11 验证。虚拟环境和运行数据默认都在仓库外。

```sh
python3.11 -m venv ../.again-venv
. ../.again-venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_preview
python manage.py import_preview_plans --owner puru-admin
python manage.py runserver --insecure 127.0.0.1:8766
```

首次体验可直接访问 [活动列表](http://127.0.0.1:8766/app/) 或 [运营后台](http://127.0.0.1:8766/manage/)。六个原型页面使用原站的预览密码。Django 会员和后台使用独立账号。首次初始化生成 `sam-demo`、`mia-demo` 和 `puru-admin`，随机登录密码、两张演示贴纸的网址和认领码保存在本机 `../.again-data/local-demo.txt`。该文件中的演示链接使用 8766 端口。

已有环境启动时执行 `migrate` 和 `runserver` 即可。`seed_preview` 只适用于空账号库，`import_preview_plans` 按原活动标识补缺，可以重复执行。要从零验证一遍，可在新终端先执行 `export PURU_DATA="$(mktemp -d)"`，再从迁移步骤开始。这个变量应在同一次验证的所有命令中保持一致。

## 评委演示环境

从空库运行 `seed_preview` 会同时准备两场环保活动。已有旧版演示账号的环境执行一次 `python manage.py prepare_judge_demo`，原示例聚会会沿用同一个活动链接。活动列表里的八场原型活动独立保留。

| 场次 | 初始时间（新西兰）与成员 |
| --- | --- |
| New Brighton beach clean-up · New Brighton Pier | 初始化前一天 9:00–11:00。Mia 主持，Sam 和 Mia 均已确认到场。 |
| Port Hills native planting · Victoria Park, Summit Road | 初始化后的第一个周日 10:00–12:00，容量 6。起点只有 Sam 报名。 |

从 `/login/?next=/me/` 分别登录两台设备，按[试玩手册](judge-playbook.html)第 1 页操作。[打印版](judge-playbook.pdf)和[路演讲稿](judge-pitch.md)使用同一组场次。重复执行准备命令会保留原日期、扫码记录、互选、已发邀请和报名。如果种植场次已过去或已有账号玩过，另一轮可在新的 `PURU_DATA` 目录按上面的空库流程初始化，并配置手机能访问的二维码根地址。

## 从页面找到实现

| 要改的功能 | 页面或入口 | 首先查看 |
| --- | --- | --- |
| 原站导航、首页活动卡、地图跳转 | `/`、`/plans.html` | [预览页与数据接口](../puru/views.py)、[浏览器端整合](../puru/static/puru/preview.js) |
| 发起活动、报名、活动成员头像高亮 | `/events/new/`、`/events/<id>/` | [活动与报名](../puru/views.py)、[发起活动](../puru/journal.py) |
| 我的行程、按月查看日历 | `/my/plans/`、`/my/calendar/` | [个人行程](../puru/journal.py) |
| 我的贴纸、公开名片、NFC 认领和碰读 | `/me/`、`/t/<public_token>/` | [贴纸和公开字段](../puru/views.py)、[数据模型](../puru/models.py) |
| 私人足迹、上传照片、再约一次 | `/my/footprints/` | [照片访问与票根](../puru/journal.py)、[墙面模板](../puru/templates/wall.html)、[实木与示例照片素材](../puru/static/puru/wall/) |
| B 端资源管理 | `/manage/` | [管理配置](../puru/admin.py)、[后台品牌模板](../puru/templates/admin/base_site.html) |

原站在浏览器解锁后加载 `preview.js`，再请求 `/app/preview/<page>/`。八个原型地点通过 `Event.preview_key` 对应数据库活动；报名人数来自 `Enrollment`。修改原 HTML 包装器、卡片选择器或活动标识时，请在原站同时检查桌面菜单、手机菜单和地图跳转。后台另设入口，会员页与后台共用 [品牌样式](../puru/static/puru/brand.css)。

## 数据与权限

- **贴纸。** 每枚 `Sticker` 对应一个实物、一种 `Variant` 和一个公开编号。首次认领使用登录账号和独立的一次性认领码，服务端条件更新持有人并核销认领码。公开名片按持有人设置返回昵称、头像或简介。
- **碰读。** Sam 用手机碰 Mia 的贴纸后，记录方向是 `Encounter(viewer=Sam, subject=Mia)`。这对用户在该方向只有一条记录。活动外也可以碰读，之后两人共同报名时，仅 Sam 的名单会高亮 Mia。
- **活动与日历。** `Enrollment(event, member)` 唯一。行程和日历读取同一份报名记录，日期按 `Pacific/Auckland` 显示。
- **私人照片。** `MemoryPin(owner, event)` 唯一。会员可以为已经开始且自己报名的活动保存票根，照片通过验证所有者的视图读取。墙上的三张 AI 示例照片独立于用户记录。发布时应继续通过应用的照片路由提供私人上传文件，避免将整个媒体目录作为公共静态文件暴露。
- **备份。** 默认数据目录含 SQLite、上传文件、会话密钥和本机演示凭据。停服后备份整个目录，可一起恢复账号、贴纸、票根和媒体。迁移文件和静态素材随 Git 版本管理。

## 验证

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

手动走查时，在一个浏览器会话用 Sam 登录，打开本机演示文件里的 Mia 贴纸链接，再看两人都已报名的活动名单。用另一浏览器会话登录 Mia，核对高亮方向。用待认领贴纸和包装码测试「My Puru」，再从一个已开始且已报名的活动保存照片，刷新足迹页确认照片仍在。

## 演示边界

本地打开贴纸网址可以验证认领、公开名片和碰读记录。实体 NFC 仍需在手机可达的 HTTPS 域名下写卡并实测。`runserver --insecure` 用于本地开发。原型聊天、贴纸配置器仍是演示交互，地图沿用八个原型地点。

## 个人二维码、Again 与邀请

每个账号在 My Puru 可以展示或放大专属二维码，即使没有实体贴纸。二维码在本机服务生成，编码随机的公开名片网址；登录后扫码与碰贴纸共用 Encounter 记录，展示字段取决于持有人的公开设置。跨设备使用时设置 `PURU_PUBLIC_ORIGIN` 为扫码手机可访问的站点根地址；本地开发也可写入 `PURU_DATA/public-origin.txt` 后重启服务。用同网 Wi-Fi 地址运行本地服务时，应将实际地址列入 `PURU_HOSTS` 并监听该地址。正式使用配置 HTTPS。

主持人可以在活动详情结束活动并勾选实际到场者。只有已结束活动的已确认到场者能在该场名单私下选择 Again。单向选择只对选择者显示，双方在同一场活动互选后，关系可用于未来的活动邀请。已报名者在未来活动详情选择互选好友发邀请；接收人在首页或 My plans 可接受或婉拒。接受与普通报名共用事务和席位检查。重复提交不会多占席，发送者可在 My plans 查看报名结果。
