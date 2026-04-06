# 我的观影记录

一个从飞书多维表格导出的静态观影记录站点。

## 本地预览

```powershell
python .\scripts\export_feishu_library.py
python .\scripts\preview_server.py
```

然后打开 `http://127.0.0.1:4173/`。

## 数据来源

- 飞书多维表格：`我的观影记录`
- Base Token：`Kw95blilXaBsnPsV2K3c0h19ndb`
- Table：`影视信息`

## 更新站点

```powershell
python .\scripts\export_feishu_library.py
git add .
git commit -m "update: sync movie log"
git push
```
