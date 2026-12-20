# 微信公众号订阅（可选）

Optional WeChat feeds use a separately installed instance of we-mp-rss. The integration is disabled until configured.

微信公众号订阅默认关闭。若需开启，请自行安装并运行第三方 [we-mp-rss](https://github.com/rachelos/we-mp-rss)，默认服务地址为 `http://127.0.0.1:8001`。若地址不同，启动应用时设置 `WECHATRSS_ORIGIN`。在应用的「设置 → 来源」添加微信订阅，粘贴 we-mp-rss 为单个公众号提供的 `/feed/MP_WXS_….xml` 地址。旧版 `/api/rss/…` 提供方需要 Token 时，请填在「同步与导入」，避免写进 URL。发布树不包含 we-mp-rss 服务或账号数据。

请自行确认你的订阅和抓取方式符合平台条款与适用规则，并尊重内容权利人的权利。
