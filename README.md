# LOL 锁英雄客户端

这是一个 Python Tkinter 桌面客户端，整合了三个模式：

- 海克斯大乱斗：用户手动添加英雄优先级列表，按顺序自动选择当前英雄或上方备选池英雄。
- 人机：选择一个目标英雄，进入普通选人后自动锁定。
- 匹配：选择一个目标英雄，进入普通选人后自动锁定。

## 运行

```powershell
cd D:\项目\脚本\lol_lock_client
python lol_lock_client.py
```

## 使用

1. 启动 LOL 客户端并登录。
2. 打开本程序。
3. 在“游戏模式”下拉框选择模式。
4. 如果是“海克斯大乱斗”，在下拉框选择英雄并点击“添加”，列表越靠上优先级越高。
5. 如果是“人机”或“匹配”，在“目标英雄”下拉框选择要锁定的英雄。
6. 点击“启动”。

`Lockfile 路径` 可以留空。程序会先自动查找客户端 lockfile，再尝试读取进程命令行。

如果 VS Code 终端或程序无法读取 LCU，但管理员 PowerShell 可以，请尝试以管理员身份运行。

## 打包 exe

如果已安装 PyInstaller：

```powershell
build_exe.bat
```

如果没有安装：

```powershell
python -m pip install pyinstaller
build_exe.bat
```

打包产物在：

```text
dist\LOL_Lock_Client.exe
```

## 说明

程序只操作 LOL 客户端本地 LCU API 的选人阶段，不包含进入游戏后的操作。
