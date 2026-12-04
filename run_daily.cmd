@echo off
REM 政策雷达 · 每日采集。计划任务调用这个脚本，不要直接调 python。
chcp 65001 >nul
cd /d "%~dp0"
if not exist logs mkdir logs

"D:\software\python\python.exe" -m policy_radar.daily >> logs\daily.log 2>&1

REM 退出码 1 = 有源报错，便于计划任务标记失败
exit /b %errorlevel%
